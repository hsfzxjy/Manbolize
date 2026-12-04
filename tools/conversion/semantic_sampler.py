"""Align exported v2 semantic sampling with the exponential race in the upstream CPU reference."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper

DECODERS = ("t2s_first_stage_decoder_fp32.onnx", "t2s_stage_decoder_fp32.onnx")


def distribution(nodes, opset, probabilities):
    # Give the actual sampler nodes many independent rows of the same distribution.
    first, last = nodes[0].input[0], nodes[-1].output[0]
    graph = helper.make_graph(
        nodes,
        "sampler_probe",
        [helper.make_tensor_value_info(first, TensorProto.FLOAT, [None, len(probabilities)])],
        [helper.make_tensor_value_info(last, TensorProto.INT64, [None, 1])],
    )
    random = next(n for n in graph.node if n.op_type.startswith("Random"))
    random.attribute.append(helper.make_attribute("seed", 731.0))
    probe = helper.make_model(graph, opset_imports=[opset], ir_version=9)
    runtime = ort.InferenceSession(probe.SerializeToString(), providers=["CPUExecutionProvider"])
    draws = 65536
    samples = runtime.run(None, {first: np.tile(np.array(probabilities, "<f4"), (draws, 1))})[0]
    return (np.bincount(samples.ravel(), minlength=len(probabilities)) / draws).tolist()


def repair(model):
    nodes = model.graph.node
    (idx,) = [i for i, n in enumerate(nodes) if n.op_type == "RandomNormalLike"]
    random, divide, choice = nodes[idx : idx + 3]
    prob, noise = random.input[0], random.output[0]
    assert nodes[idx - 1].op_type == "Softmax" and nodes[idx - 1].output[0] == prob
    assert divide.op_type == "Div" and list(divide.input) == [prob, noise]
    assert choice.op_type == "ArgMax" and choice.input[0] == divide.output[0]
    # For U uniform on (0,1), -log(U) has the unit exponential distribution.
    # Keep U positive before taking the logarithm. VITS uses genuine Gaussian noise.
    uniform = noise + "_uniform"
    log = noise + "_log"
    replacement = [
        helper.make_node(
            "RandomUniformLike",
            [prob],
            [uniform],
            dtype=TensorProto.FLOAT,
            low=float(np.finfo("float32").tiny),
            high=1.0,
        ),
        helper.make_node("Log", [uniform], [log]),
        helper.make_node("Neg", [log], [noise]),
    ]
    opset = next(o for o in model.opset_import if not o.domain)
    reports = []
    for probs in ([0.0, 0.70, 0.20, 0.08, 0.02], [0.0, 1.0, 0.0, 0.0, 0.0]):
        before = distribution([random, divide, choice], opset, probs)
        after = distribution([*replacement, divide, choice], opset, probs)
        assert max(abs(np.array(after) - probs)) < 0.01 and after[0] == 0.0
        assert before[0] > 0.01
        reports.append(dict(expected=probs, normal=before, exponential=after))
    del nodes[idx]
    for i, node in enumerate(replacement):
        nodes.insert(idx + i, node)
    return reports


def reference_settings(graph, prefill):
    producers = {output: n for n in graph.node for output in n.output}
    (topk,) = [n for n in graph.node if n.op_type == "TopK"]
    reshape = producers[topk.input[1]]
    value = producers[reshape.input[0]]
    assert reshape.op_type == "Reshape" and value.op_type == "Constant"
    assert numpy_helper.to_array(value.attribute[0].t).item() == 15
    value.attribute[0].t.CopyFrom(numpy_helper.from_array(np.array(5, np.int64)))
    if prefill:
        # infer_panel_naive drops the EOS class before sampling the first generated token.
        (gather,) = [n for n in graph.node if n.op_type == "GatherElements"]
        logits = gather.input[0]
        consumers = [n for n in graph.node if logits in n.input]
        assert sorted(n.op_type for n in consumers) == ["GatherElements", "ScatterElements"]
        crop = "prefill_logits_without_eos"
        start, end, axis = (crop + s for s in ("_start", "_end", "_axis"))
        for n in consumers:
            n.input[0] = crop
        for name, index in ((start, 0), (end, -1), (axis, -1)):
            graph.initializer.append(numpy_helper.from_array(np.array([index], np.int64), name))
        i = next(i for i, n in enumerate(graph.node) if logits in n.output)
        graph.node.insert(i + 1, helper.make_node("Slice", [logits, start, end, axis], [crop]))


def build(source, dest, *, reference=False):
    dest.mkdir(parents=True, exist_ok=False)
    shutil.copytree(source, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*DECODERS))
    manifest = dest / "manifest.json"
    data = json.loads(manifest.read_bytes())
    report = {}
    for name in DECODERS:
        path = dest / "models" / name
        model = onnx.load(source / "models" / name, load_external_data=False)
        report[name] = repair(model)
        if reference:
            reference_settings(model.graph, name == DECODERS[0])
        onnx.save(model, path)
        row = next(r for r in data["models"] if r["file"] == "models/" + name)
        row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument(
        "--reference-settings",
        action="store_true",
        help="Match top-k 5 and first-token EOS masking in the pinned reference run.",
    )
    args = p.parse_args()
    build(args.source, args.dest, reference=args.reference_settings)
