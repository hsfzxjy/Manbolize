"""Adapt the pinned phone-level export to the native token-level frontend."""

import json
import hashlib
from pathlib import Path

import onnx
from onnx import TensorProto as T, helper

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / ".cache/models/GenieData(Optional)/RoBERTa/RoBERTa.onnx"


def adapt(package):
    model = onnx.load(ORIGINAL)
    graph = model.graph
    i = next(i for i, n in enumerate(graph.node) if list(n.output) == ["/Slice_output_0"])
    assert graph.node[i].op_type == "Slice" and graph.input[2].name == "repeats"
    del graph.node[i + 1 :]
    del graph.input[2:]
    graph.input.append(helper.make_tensor_value_info("token_type_ids", T.INT64, [1, "seq_len"]))
    graph.node.append(helper.make_node("Cast", ["/Slice_output_0"], ["tokens"], to=T.FLOAT))
    del graph.output[:]
    graph.output.append(helper.make_tensor_value_info("tokens", T.FLOAT, ["characters", 1024]))
    del graph.value_info[:]
    target = package / "models/roberta.onnx"
    onnx.save(model, target)
    manifest = package / "manifest.json"
    info = json.loads(manifest.read_text(encoding="utf-8"))
    with target.open("rb") as f:
        next(x for x in info["models"] if x["role"] == "roberta")["sha256"] = hashlib.file_digest(
            f, "sha256"
        ).hexdigest()
    manifest.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    adapt(ROOT / "artifacts/formant")
