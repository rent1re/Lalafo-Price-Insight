"""MobileNetV2 embeddings through onnxruntime (choice and measurements: docs/photo-search.md).

numpy, Pillow and onnxruntime are imported here only, and only when photo search is on.
"""

import io
import logging
from pathlib import Path
from threading import Lock
from app.application.ports import EmbeddingFailed, ImageEmbedder

log = logging.getLogger("uvicorn.error")

SIZE = 224
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
# A phone photo can be 12 MP; decoding it whole needs ~40 MB. The search endpoint already
# shrinks it, uploads are at most 1 MB, and this cap protects from decompression bombs.
MAX_PIXELS = 40_000_000


def _image(content: bytes):
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(content))
        if img.width * img.height > MAX_PIXELS:
            raise EmbeddingFailed("image too large")
        img.draft("RGB", (SIZE * 2, SIZE * 2))  # JPEG decodes at a reduced size
        return img.convert("RGB")
    except EmbeddingFailed:
        raise
    except Exception as exc:  # Pillow raises many types for broken files
        raise EmbeddingFailed(f"unreadable image: {type(exc).__name__}") from None


class OnnxImageEmbedder(ImageEmbedder):
    """Loads the model on first use, once, with one thread (Render free has a fraction of a CPU)."""

    def __init__(self, model_path: Path):
        self.model_path = Path(model_path)
        self._session = None
        self._lock = Lock()

    def ready(self) -> bool:
        return self.model_path.is_file()

    def _load(self):
        with self._lock:
            if self._session is None:
                import onnxruntime as ort

                if not self.ready():
                    raise EmbeddingFailed(f"model not found: {self.model_path}")
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 1
                opts.inter_op_num_threads = 1
                opts.enable_cpu_mem_arena = False
                self._session = ort.InferenceSession(
                    str(self.model_path), opts, providers=["CPUExecutionProvider"]
                )
                log.info("Photo search model loaded: %s", self.model_path.name)
        return self._session

    def embed(self, content):
        import numpy as np
        from PIL import Image

        session = self._load()
        img = _image(content).resize((SIZE, SIZE), Image.BILINEAR)
        x = (np.asarray(img, dtype=np.float32) / 255 - MEAN) / STD
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        try:
            out = session.run(
                [session.get_outputs()[0].name], {session.get_inputs()[0].name: x}
            )[0]
        except Exception as exc:
            raise EmbeddingFailed(f"model failed: {type(exc).__name__}") from None
        v = out.reshape(-1)
        norm = float(np.linalg.norm(v))
        if not norm:
            raise EmbeddingFailed("empty vector")
        return (v / norm).astype("<f2").tobytes()

    def nearest(self, query, vectors, top):
        return nearest(query, vectors, top)


def nearest(query: bytes, vectors: dict, top: int):
    """Cosine similarity of unit float16 vectors, mapped to 0..1."""
    import numpy as np

    if not vectors:
        return []
    q = np.frombuffer(query, dtype="<f2").astype(np.float32)
    ids = [i for i, v in vectors.items() if len(v) == len(query)]
    if not ids:
        return []
    m = np.frombuffer(b"".join(vectors[i] for i in ids), dtype="<f2").astype(np.float32)
    scores = m.reshape(len(ids), -1) @ q
    order = np.argsort(-scores)[:top]
    return [(ids[i], float(max(0.0, min(1.0, scores[i])))) for i in order]
