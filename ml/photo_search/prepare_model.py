"""Download MobileNetV2 (ONNX Model Zoo, Apache 2.0), check it and expose the pooled vector.

    pip install onnx && python ml/photo_search/prepare_model.py ml/models/mobilenetv2-emb.onnx

Runs in a separate Docker stage, so the onnx package never reaches the API image.
The model is not kept in git.
"""

import hashlib
import sys
import urllib.request
from pathlib import Path

URL = (
    "https://github.com/onnx/models/raw/main/validated/vision/classification/"
    "mobilenet/model/mobilenetv2-12.onnx"
)
SHA256 = "c0c3f76d93fa3fd6580652a45618618a220fced18babf65774ed169de0432ad5"


def main(target: str) -> int:
    import onnx

    with urllib.request.urlopen(URL, timeout=120) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != SHA256:
        print(f"checksum mismatch: {digest}", file=sys.stderr)
        return 1
    model = onnx.load_from_string(data)
    # The 1280-d vector after global pooling, before the ImageNet classifier.
    # Nodes are stored in topological order: drop everything after the pooling.
    nodes = model.graph.node
    last = max(i for i, n in enumerate(nodes) if n.op_type in ("GlobalAveragePool", "ReduceMean"))
    pool = nodes[last].output[0]
    del nodes[last + 1 :]
    used = {i for n in nodes for i in n.input}
    keep = [t for t in model.graph.initializer if t.name in used]
    del model.graph.initializer[:]
    model.graph.initializer.extend(keep)
    del model.graph.output[:]
    model.graph.output.append(
        onnx.helper.make_tensor_value_info(pool, onnx.TensorProto.FLOAT, ["N", 1280, 1, 1])
    )
    onnx.checker.check_model(model)
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, target)
    print("model ready:", target)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
