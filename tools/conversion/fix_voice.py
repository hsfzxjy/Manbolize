"""Freeze the reference encoder from the native baseline capture; retain the original pack."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto as T, helper, numpy_helper

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "artifacts/formant"
FIXED = ROOT / "artifacts/formant-fixed"


def freeze(
    base=BASE, fixed=FIXED, capture=ROOT / "artifacts/conditioning", native=ROOT / "build/Release"
):
    subprocess.run([native / "FreezeVoice.exe", base, capture], check=True)
    x = np.fromfile(capture / "hubert-input.f32", dtype="<f4").reshape(1, -1)
    y = np.fromfile(capture / "hubert-output.f32", dtype="<f4").reshape(1, 768, -1)
    if not np.isfinite(y).all() or y.std() == 0:
        raise ValueError("Invalid HuBERT conditioning")
    graph = helper.make_graph(
        [helper.make_node("Identity", ["conditioning"], ["last_hidden_state"])],
        "fixed_voice_reference",
        [helper.make_tensor_value_info("input_values", T.FLOAT, x.shape)],
        [helper.make_tensor_value_info("last_hidden_state", T.FLOAT, y.shape)],
        [numpy_helper.from_array(y, "conditioning")],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9)
    session = ort.InferenceSession(model.SerializeToString(), providers=["CPUExecutionProvider"])
    np.testing.assert_array_equal(session.run(None, {"input_values": x})[0], y)
    fixed.mkdir(exist_ok=True)
    shutil.copytree(
        base, fixed, dirs_exist_ok=True, ignore=shutil.ignore_patterns("chinese-hubert-base*")
    )
    path = fixed / "models/chinese-hubert-base.onnx"
    onnx.save(model, path)
    manifest = fixed / "manifest.json"
    obj = json.loads(manifest.read_text(encoding="utf-8"))
    next(m for m in obj["models"] if m["role"] == "chinese_hubert")["sha256"] = hashlib.sha256(
        path.read_bytes()
    ).hexdigest()
    manifest.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    print("PASS native HuBERT output bit-identical", y.shape, "bytes", path.stat().st_size)
    return fixed


if __name__ == "__main__":
    freeze()
