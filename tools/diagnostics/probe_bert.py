"""Measure phone expansion parity and device execution on the pinned Chinese text encoder."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort
import openvino as ov
from tools.conversion.bert import ORIGINAL, ROOT

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("devices", nargs="*", default=["GPU", "NPU"])
parser.add_argument("--model", type=Path, default=ROOT / "artifacts/formant/models/roberta.onnx")
args = parser.parse_args()
TEXT = "重庆的银行今天几点开门？"
vocab = (ORIGINAL.parent / "roberta_tokenizer/vocab.txt").read_text(encoding="utf-8").splitlines()
ids = np.array([[101, *(vocab.index(c) for c in TEXT), 102]], dtype=np.int64)
mask = np.ones_like(ids)
repeats = np.array([1 + (i % 3) for i in range(len(TEXT))], dtype=np.int64)
common = {"input_ids": ids, "attention_mask": mask}
feed = dict(common, token_type_ids=np.zeros_like(ids))
opts = ort.SessionOptions()
opts.intra_op_num_threads = 4
ref = (
    ort.InferenceSession(str(ORIGINAL), opts, providers=["CPUExecutionProvider"])
    .run(None, dict(common, repeats=repeats))[0]
    .astype("float32")
)
baseline = ort.InferenceSession(str(args.model), opts, providers=["CPUExecutionProvider"]).run(
    None, feed
)[0]
assert np.array_equal(np.repeat(baseline, repeats, axis=0), ref)
print("PASS exact CPU phone features", ref.shape, flush=True)
core = ov.Core()
for device in args.devices:
    try:
        model = core.read_model(args.model)
        model.reshape({p: [1, 64] for p in model.inputs})
        inputs = {
            p.any_name: np.pad(feed[p.any_name], ((0, 0), (0, 64 - ids.size))) for p in model.inputs
        }
        t = perf_counter()
        compiled = core.compile_model(model, device)
        compile_s = perf_counter() - t
        t = perf_counter()
        result = compiled(inputs)[0][: len(TEXT)].astype("float32")
        elapsed = perf_counter() - t
        rel = float(np.linalg.norm(result - baseline) / np.linalg.norm(baseline))
        print(
            json.dumps(
                dict(
                    device=device,
                    actual=compiled.get_property("EXECUTION_DEVICES"),
                    compile_s=compile_s,
                    infer_s=elapsed,
                    rel_l2=rel,
                    max_abs=float(np.abs(result - baseline).max()),
                )
            ),
            flush=True,
        )
        if not np.isfinite(rel) or rel > 0.05:
            raise RuntimeError("Feature mismatch")
    except Exception as exc:
        print(f"FAIL {device} {exc}", flush=True)
        raise SystemExit(1) from exc
