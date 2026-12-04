"""Evaluate activation and weight QDQ with real native Mandarin calibration and holdout feeds."""

import hashlib
import json
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import CalibrationDataReader, QuantType, quantize_static

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "artifacts/formant-fixed/models"
SOURCE = MODELS / "t2s_encoder_fp32.onnx"
CAPTURES = ROOT / "artifacts/encoder-captures"


def tensor(index, name, captures=CAPTURES):
    folder = captures / str(index)
    shape = tuple(map(int, (folder / (name + ".shape")).read_text().split()))
    dtype = "<i8" if name.endswith("_seq") or name == "prompts" else "<f4"
    return np.fromfile(folder / (name + ".bin"), dtype=dtype).reshape(shape)


def feed(index, captures=CAPTURES):
    return {
        n: tensor(index, n, captures)
        for n in ("ssl_content", "ref_seq", "ref_bert", "text_seq", "text_bert")
    }


class Calibration(CalibrationDataReader):
    def __init__(self):
        self.samples = iter(feed(i) for i in range(3))

    def get_next(self):
        return next(self.samples, None)


def evaluate():
    out = ROOT / "artifacts/quant"
    # Expand the external float tensors into one file for the ORT calibration reader.
    model = onnx.load(SOURCE)
    onnx.external_data_helper.convert_model_from_external_data(model)
    src = out / "encoder-embedded.onnx"
    onnx.save(model, src)
    for label, nodes in [("all", None), ("text-projection", ["/encoder/bert_proj/MatMul"])]:
        path = out / f"encoder-qdq-{label}.onnx"
        quantize_static(
            src,
            path,
            Calibration(),
            activation_type=QuantType.QInt8,
            weight_type=QuantType.QInt8,
            per_channel=True,
            nodes_to_quantize=nodes,
            op_types_to_quantize=["Conv", "MatMul"],
        )
        runtime = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        rows = []
        for i in range(3, 6):
            x, codes = runtime.run(["x", "prompts"], feed(i))
            ref = tensor(i, "x")
            rel = float(np.linalg.norm(x - ref) / np.linalg.norm(ref))
            diffs = int(np.count_nonzero(codes != tensor(i, "prompts")))
            rows.append(dict(capture=i, relative_l2=rel, prompt_differences=diffs))
        result = dict(
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            bytes=path.stat().st_size,
            calibration=[0, 1, 2],
            holdout=rows,
            stage_pass=all(
                r["relative_l2"] <= 0.025 and r["prompt_differences"] == 0 for r in rows
            ),
        )
        path.with_suffix(".json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(label, result, flush=True)


if __name__ == "__main__":
    evaluate()
