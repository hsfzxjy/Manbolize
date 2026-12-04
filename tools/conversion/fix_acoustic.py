"""Specialize the v2 waveform graph to the reference and check real pre-noise tensors."""

import hashlib
import json
import shutil

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper

from tools.conversion.align_voice import ORACLE, OUT as ALIGNED
from tools.conversion.fetch_models import ROOT

STYLE = "/vq_model/ref_enc/Unsqueeze_6_output_0"
PRIOR = ["/vq_model/enc_p/Split_output_0", "/vq_model/enc_p/Split_output_1"]
DEST = ROOT / "artifacts/formant-v2"


def prune(graph, outputs):
    needed = set(outputs)
    nodes = []
    for node in reversed(graph.node):
        if needed.intersection(node.output):
            nodes.append(node)
            needed.update(node.input)
    weights = [t for t in graph.initializer if t.name in needed]
    del graph.node[:]
    graph.node.extend(reversed(nodes))
    del graph.initializer[:]
    graph.initializer.extend(weights)


def embedded(model, packed):
    # Upstream stores FP16 on disk with offsets and sizes in FP32 address space.
    for w in model.graph.initializer:
        if w.data_location != TensorProto.EXTERNAL:
            continue
        data = {e.key: e.value for e in w.external_data}
        offset, length = int(data["offset"]), int(data["length"])
        assert data["location"] == "vits_fp32.bin" and w.data_type == TensorProto.FLOAT
        values = np.frombuffer(packed, "<f2", count=length // 4, offset=offset // 2).astype("<f4")
        w.CopyFrom(numpy_helper.from_array(values.reshape(w.dims), w.name))


def probe(model, packed, outputs):
    prune(model.graph, outputs)
    embedded(model, packed)
    del model.graph.output[:]
    for name in outputs:
        model.graph.output.append(
            helper.make_tensor_value_info(name, TensorProto.FLOAT, [1, None, None])
        )
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    return ort.InferenceSession(
        model.SerializeToString(), options, providers=["CPUExecutionProvider"]
    )


def compare(candidate, expected):
    rel = float(np.linalg.norm(candidate - expected) / np.linalg.norm(expected))
    if not np.isfinite(rel):
        raise ValueError("Nonfinite output")
    return rel


def build(aligned=ALIGNED, dest=DEST, oracle=ORACLE, report=ROOT / "artifacts/acoustic-gate.json"):
    src = aligned / "models/vits_fp32.onnx"
    packed = src.with_suffix(".bin").read_bytes()

    def load():
        return onnx.load(src, load_external_data=False)

    style = np.load(oracle / "style.npy")
    audio = np.load(oracle / "ref_audio.npy")
    rows = json.loads((oracle / "report.json").read_text(encoding="utf-8"))
    feeds = [
        dict(
            text_seq=np.array([row["phones"]], dtype=np.int64),
            pred_semantic=np.load(oracle / f"semantic-{i}.npy"),
            ref_audio=audio,
        )
        for i, row in enumerate(rows)
    ]
    original = probe(load(), packed, [STYLE, *PRIOR])
    model = load()
    style_node = next(n for n in model.graph.node if STYLE in n.output)
    model.graph.node.remove(style_node)
    model.graph.initializer.append(numpy_helper.from_array(style, STYLE))
    prune(model.graph, ["audio"])
    cut = onnx.ModelProto()
    cut.CopyFrom(model)
    fixed = probe(cut, packed, PRIOR)
    metrics = []
    for i, feed in enumerate(feeds):
        before = original.run(None, feed)
        after = fixed.run(None, feed)
        refs = [np.load(oracle / f"{name}-{i}.npy") for name in ("mean", "logscale")]
        metrics.append(
            dict(
                style_l2=compare(before[0], style),
                prior_before=[compare(a, b) for a, b in zip(before[1:], refs)],
                prior_after=[compare(a, b) for a, b in zip(after, refs)],
            )
        )
    report.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(metrics, flush=True)
    assert all(max(row["prior_after"]) < 0.025 for row in metrics), "Acoustic gate failed"
    dest.mkdir(exist_ok=False)
    shutil.copytree(aligned, dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns("vits_fp32.*"))
    dst = dest / "models" / src.name
    with dst.with_suffix(".bin").open("wb") as file:
        for w in model.graph.initializer:
            if w.data_location != TensorProto.EXTERNAL:
                continue
            ext = {e.key: e for e in w.external_data}
            offset, length = int(ext["offset"].value) // 2, int(ext["length"].value) // 2
            ext["offset"].value = str(file.tell() * 2)
            file.write(packed[offset : offset + length])
    onnx.save(model, dst)
    manifest = dest / "manifest.json"
    obj = json.loads(manifest.read_text(encoding="utf-8"))
    enc = dest / "models/t2s_encoder_fp32.onnx"
    graph = onnx.load(enc)
    for name in ("ref_seq", "ref_bert"):
        # One tone on the repeated word 慢慢 differs between the two text frontends.
        # Use the official expansion of this immutable prompt for every target.
        fixed_name = "fixed_" + name
        graph.graph.initializer.append(
            numpy_helper.from_array(np.load(oracle / (name + ".npy")), fixed_name)
        )
        for node in graph.graph.node:
            for i, src_name in enumerate(node.input):
                if src_name == name:
                    node.input[i] = fixed_name
    onnx.checker.check_model(graph)
    onnx.save(graph, enc)
    for role, path in [("vits", dst), ("t2s_encoder", enc)]:
        next(r for r in obj["models"] if r["role"] == role)["sha256"] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    manifest.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    print(
        "VITS graph and packed bytes", dst.stat().st_size + dst.with_suffix(".bin").stat().st_size
    )


if __name__ == "__main__":
    build()
