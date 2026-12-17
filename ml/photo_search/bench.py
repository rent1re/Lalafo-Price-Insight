"""Photo search: pHash + colour histogram vs MobileNetV2 (ONNX) embeddings.

Measured for KAN-124, results in docs/photo-search.md. Needs its own environment, not the API's:
  pip install onnxruntime onnx pillow numpy psutil
  curl -L -o ml/photo_search/model/mobilenetv2-12.onnx \
    https://github.com/onnx/models/raw/main/validated/vision/classification/mobilenet/model/mobilenetv2-12.onnx
Run each method in its own process so memory is measured cleanly:
  python ml/photo_search/bench.py export path/to/local.db   # demo listing photos (our own illustrations)
  python ml/photo_search/bench.py phash
  python ml/photo_search/bench.py onnx
Data and model stay out of git (.gitignore).
"""

import io
import json
import os
import random
import sqlite3
import sys
import time
from pathlib import Path

import psutil

HERE = Path(__file__).parent
DATA = HERE / "data"
proc = psutil.Process()


def rss():
    return proc.memory_info().rss / 2**20


def export():
    from PIL import Image  # noqa: F401

    DATA.mkdir(exist_ok=True)
    db = sqlite3.connect(sys.argv[2])
    photos = dict(db.execute("select id, content from photos"))
    rows = [
        (lid, cat, url, photos[url.rsplit("/", 1)[1].split(".")[0].replace("-", "")])
        for lid, cat, url in db.execute(
            "select id, category, photo_url from listings where photo_url != ''"
        )
    ]
    if not rows:
        raise SystemExit("no photos")
    meta = []
    for lid, cat, url, content in rows:
        name = f"{len(meta):02d}.jpg"
        (DATA / name).write_bytes(content)
        meta.append({"file": name, "category": cat})
    (DATA / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
    print("exported", len(meta))


def augment(img, rnd):
    """A phone photo of the same item: crop, tilt, light, blur, background, JPEG."""
    from PIL import Image, ImageEnhance, ImageFilter

    w, h = img.size
    s = rnd.uniform(0.75, 0.92)
    cw, ch = int(w * s), int(h * s)
    x, y = rnd.randint(0, w - cw), rnd.randint(0, h - ch)
    img = img.crop((x, y, x + cw, y + ch))
    bg = tuple(rnd.randint(150, 240) for _ in range(3))
    img = img.rotate(rnd.uniform(-10, 10), expand=True, fillcolor=bg)
    img = ImageEnhance.Brightness(img).enhance(rnd.uniform(0.75, 1.25))
    img = ImageEnhance.Contrast(img).enhance(rnd.uniform(0.8, 1.2))
    img = ImageEnhance.Color(img).enhance(rnd.uniform(0.8, 1.2))
    if rnd.random() < 0.5:
        img = img.filter(ImageFilter.GaussianBlur(rnd.uniform(0.5, 1.5)))
    # A phone shot is larger and has a different aspect.
    canvas = Image.new("RGB", (int(img.width * 1.15), int(img.height * 1.3)), bg)
    canvas.paste(img, ((canvas.width - img.width) // 2, (canvas.height - img.height) // 2))
    canvas = canvas.resize((1600, int(1600 * canvas.height / canvas.width)))
    buf = io.BytesIO()
    canvas.save(buf, "JPEG", quality=rnd.randint(55, 85))
    return buf.getvalue()


def load_set():
    meta = json.loads((DATA / "meta.json").read_text())
    rnd = random.Random(7)
    from PIL import Image

    queries = []
    for i, m in enumerate(meta):
        img = Image.open(DATA / m["file"]).convert("RGB")
        for _ in range(3):
            queries.append((i, augment(img, rnd)))
    return meta, queries


# --- pHash + histogram -------------------------------------------------------


def phash_features(data: bytes):
    import numpy as np
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    img.draft("RGB", (256, 256))  # JPEG decodes at a reduced size: less memory
    img = img.convert("RGB")
    img.thumbnail((256, 256))
    # pHash: 32x32 grey, 2-D DCT, top-left 8x8 above the median.
    g = np.asarray(img.convert("L").resize((32, 32), Image.LANCZOS), dtype=np.float32)
    n = 32
    k = np.arange(n)
    dct = np.cos(np.pi / n * (k[:, None] + 0.5) * k[None, :]).T
    d = dct @ g @ dct.T
    low = d[:8, :8].flatten()
    bits = (low > np.median(low[1:])).astype(np.uint8)
    # HSV histogram 8x4x4 on the central 80 % (the item, less background).
    w, h = img.size
    c = img.crop((w // 10, h // 10, w - w // 10, h - h // 10)).convert("HSV")
    hsv = np.asarray(c).reshape(-1, 3)
    idx = (hsv[:, 0] // 32) * 16 + (hsv[:, 1] // 64) * 4 + (hsv[:, 2] // 64)
    hist = np.bincount(idx, minlength=128).astype(np.float32)
    hist /= hist.sum()
    return bits, hist


def phash_score(a, b):
    import numpy as np

    ham = np.count_nonzero(a[0] != b[0]) / 64
    inter = np.minimum(a[1], b[1]).sum()  # histogram intersection, 1 = same colours
    return 0.5 * (1 - ham) + 0.5 * inter


# --- ONNX --------------------------------------------------------------------


def onnx_session():
    import onnx
    import onnxruntime as ort

    path = HERE / "model" / "mobilenetv2-12.onnx"
    emb = HERE / "model" / "mobilenetv2-emb.onnx"
    if not emb.exists():
        m = onnx.load(path)
        # The pooled 1280-d vector before the classifier.
        pool = [n for n in m.graph.node if n.op_type in ("GlobalAveragePool", "ReduceMean")][-1]
        m.graph.output.insert(0, onnx.helper.make_tensor_value_info(pool.output[0], onnx.TensorProto.FLOAT, None))
        onnx.save(m, emb)
        del m
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1  # Render free: a fraction of one CPU
    opts.enable_cpu_mem_arena = False
    return ort.InferenceSession(str(emb), opts, providers=["CPUExecutionProvider"])


def onnx_features(sess, data: bytes):
    import numpy as np
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    img.draft("RGB", (256, 256))
    img = img.convert("RGB").resize((224, 224), Image.BILINEAR)
    x = (np.asarray(img, dtype=np.float32) / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    v = sess.run([sess.get_outputs()[0].name], {sess.get_inputs()[0].name: x})[0].reshape(-1)
    return v / np.linalg.norm(v)


# --- run ---------------------------------------------------------------------


def evaluate(method):
    start_rss = rss()
    t0 = time.perf_counter()
    if method == "phash":
        import numpy as np  # noqa: F401
        from PIL import Image  # noqa: F401

        feat = phash_features
        score = phash_score
        size = 8 + 128 * 4
    else:
        sess = onnx_session()
        feat = lambda d: onnx_features(sess, d)  # noqa: E731
        score = lambda a, b: float(a @ b)  # noqa: E731
        size = 1280 * 4
    load_s = time.perf_counter() - t0
    after_load = rss()
    meta, queries = load_set()
    index = [feat((DATA / m["file"]).read_bytes()) for m in meta]
    times, top1, top5, cat5 = [], 0, 0, 0
    peak = rss()
    for truth, q in queries:
        t = time.perf_counter()
        f = feat(q)
        ranked = sorted(range(len(index)), key=lambda i: -score(f, index[i]))
        times.append(time.perf_counter() - t)
        peak = max(peak, rss())
        top1 += ranked[0] == truth
        top5 += truth in ranked[:5]
        cat5 += sum(meta[i]["category"] == meta[truth]["category"] for i in ranked[:5]) / 5
    n = len(queries)
    times.sort()
    print(json.dumps({
        "method": method,
        "queries": n,
        "top1_same_listing": round(top1 / n, 3),
        "top5_same_listing": round(top5 / n, 3),
        "precision5_same_category": round(cat5 / n, 3),
        "ms_per_query_median": round(1000 * times[n // 2], 1),
        "ms_per_query_p95": round(1000 * times[int(n * 0.95)], 1),
        "load_s": round(load_s, 2),
        "rss_start_mb": round(start_rss),
        "rss_after_load_mb": round(after_load),
        "rss_peak_mb": round(peak),
        "vector_bytes": size,
    }, ensure_ascii=False))


if __name__ == "__main__":
    export() if sys.argv[1] == "export" else evaluate(sys.argv[1])
