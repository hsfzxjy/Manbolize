"""Measure an isolated per-channel INT8 weight-only Chinese encoder candidate."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto as T, helper, numpy_helper

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/formant-fixed/models/roberta.onnx"
OUT = ROOT / "artifacts/quant/roberta-int8.onnx"
HOLDOUT = [
    "窗外的风停了。",
    "他把重要的行李送到重庆。",
    "二零二六年十二月，银行重新开门营业。",
    "好！",
]


def compress(base=BASE, out=OUT):
    model = onnx.load(base)
    nodes = []
    for w in list(model.graph.initializer):
        if w.data_type != T.FLOAT16 or len(w.dims) != 2 or np.prod(w.dims) < 200000:
            continue
        name = w.name
        a = numpy_helper.to_array(w).astype("float32")
        axis = 1 if "embeddings" in name else 0
        scale = np.maximum(np.max(abs(a), axis=axis, keepdims=True) / 127, 1e-7)
        quant = np.rint(a / scale).clip(-127, 127).astype("int8")
        model.graph.initializer.remove(w)
        for array, suffix in [(quant, ".int8"), (scale.astype("float16"), ".scale")]:
            model.graph.initializer.append(numpy_helper.from_array(array, name + suffix))
        nodes.extend(
            [
                helper.make_node("Cast", [name + ".int8"], [name + ".cast"], to=T.FLOAT16),
                helper.make_node("Mul", [name + ".cast", name + ".scale"], [name]),
            ]
        )
    assert nodes
    original = list(model.graph.node)
    del model.graph.node[:]
    model.graph.node.extend(nodes + original)
    out.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, out)


def assess(candidate, base=BASE):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    a, b = [
        ort.InferenceSession(str(p), opts, providers=["CPUExecutionProvider"])
        for p in (base, candidate)
    ]
    vocab = (base.parent / "vocab.txt").read_text(encoding="utf-8").splitlines()
    rows = []
    for text in HOLDOUT:
        ids = np.array([[101, *(vocab.index(c) for c in text), 102]], dtype=np.int64)
        inputs = dict(
            input_ids=ids, attention_mask=np.ones_like(ids), token_type_ids=np.zeros_like(ids)
        )
        ref = a.run(None, inputs)[0].ravel()
        value = b.run(None, inputs)[0].ravel()
        rows.append(
            dict(
                text=text,
                rel_l2=float(np.linalg.norm(ref - value) / np.linalg.norm(ref)),
                cosine=float(np.dot(ref, value) / (np.linalg.norm(ref) * np.linalg.norm(value))),
            )
        )
    with candidate.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    result = dict(
        file=candidate.name,
        sha256=digest,
        bytes=candidate.stat().st_size,
        holdout=rows,
        stage_pass=all(r["rel_l2"] <= 0.025 and r["cosine"] >= 0.999 for r in rows),
    )
    print(json.dumps(result, ensure_ascii=False), flush=True)
    candidate.with_suffix(".json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=BASE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    compress(args.source, args.out)
    if not assess(args.out, args.source)["stage_pass"]:
        raise SystemExit("Encoder holdout failed")
