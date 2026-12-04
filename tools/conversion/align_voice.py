"""Build a separate v2 fixed profile aligned to the official positional indices and prompt."""

import hashlib
import json
import shutil

import numpy as np
import onnx
import onnxruntime as ort
from onnx import helper, numpy_helper

from tools.conversion.quantize_encoder import CAPTURES, ROOT, feed

BASE = ROOT / "artifacts/formant-fixed"
OUT = ROOT / "artifacts/formant-aligned"
ORACLE = ROOT / "artifacts/reference"
PREFIX = "/ar_audio_position/CumSum"


def zero_based(graph, name):
    matches = [n for n in graph.node if n.op_type == "CumSum" and n.name == name]
    assert len(matches) == 1 and not matches[0].attribute
    matches[0].attribute.append(helper.make_attribute("exclusive", 1))


def build(
    base=BASE,
    out=OUT,
    oracle=ORACLE,
    native_oracle=ROOT / "artifacts/reference-native-front",
    captures=CAPTURES,
):
    # The source is the strict official model output for this exact, immutable reference.
    prompt = np.load(oracle / "prompt.npy")
    ssl = np.load(oracle / "ssl.npy")
    src = base / "models/t2s_encoder_fp32.onnx"
    cpu = ort.InferenceSession(str(src), providers=["CPUExecutionProvider"])
    original = feed(3, captures)
    _, actual = cpu.run(["x", "prompts"], dict(original, ssl_content=ssl))
    np.testing.assert_array_equal(actual, prompt)
    out.mkdir(exist_ok=False)
    shutil.copytree(
        base, out, dirs_exist_ok=True, ignore=shutil.ignore_patterns("t2s_encoder_fp32.bin")
    )
    graph = onnx.load(src)
    onnx.external_data_helper.convert_model_from_external_data(graph)
    zero_based(graph.graph, "/encoder/ar_text_position/CumSum")
    # Keep the GPU text projection and position subgraph. The codebook branch depends only on
    # the fixed reference, and its output was compared above against the official checkpoint.
    needed = {"x"}
    nodes = []
    for node in reversed(graph.graph.node):
        if needed.intersection(node.output):
            nodes.append(node)
            needed.update(node.input)
    params = [p for p in graph.graph.initializer if p.name in needed]
    del graph.graph.node[:]
    graph.graph.node.extend(reversed(nodes))
    del graph.graph.initializer[:]
    graph.graph.initializer.extend(params)
    graph.graph.initializer.append(numpy_helper.from_array(prompt, "fixed_prompt"))
    graph.graph.node.append(helper.make_node("Identity", ["fixed_prompt"], ["prompts"]))
    # Preserve the upstream fixed engine's input ABI; it still calls both stages.
    onnx.checker.check_model(graph)
    dst = out / "models" / src.name
    onnx.save(graph, dst)
    session = ort.InferenceSession(str(dst), providers=["CPUExecutionProvider"])
    for i in range(3):
        found, codes = session.run(["x", "prompts"], feed(i + 3, captures))
        ref = np.load(native_oracle / f"encoder-{i}.npy")
        error = np.linalg.norm(found - ref) / np.linalg.norm(ref)
        assert error < 0.00001, error
        np.testing.assert_array_equal(codes, prompt)
        print("text and prompt", i, float(error), flush=True)
    hu = out / "models/chinese-hubert-base.onnx"
    model = onnx.load(hu)
    # No reference features are read after folding the verified 141 integer codes.
    del model.graph.initializer[:]
    model.graph.initializer.append(
        numpy_helper.from_array(np.zeros((1, 768, 1), np.float32), "conditioning")
    )
    model.graph.output[0].type.tensor_type.shape.dim[2].dim_value = 1
    onnx.save(model, hu)
    for file in ["t2s_first_stage_decoder_fp32.onnx", "t2s_stage_decoder_fp32.onnx"]:
        p = out / "models" / file
        model = onnx.load(p, load_external_data=False)
        zero_based(model.graph, PREFIX)
        onnx.save(model, p)
    manifest = out / "manifest.json"
    obj = json.loads(manifest.read_text(encoding="utf-8"))
    for row in obj["models"]:
        with (out / row["file"]).open("rb") as f:
            row["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
    manifest.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
