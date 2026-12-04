"""Weight-only INT8 for both v2 AR graphs, sharing one on-disk weight file."""

import argparse
import hashlib
import json
import shutil

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto as T, helper, numpy_helper

from tools.conversion.fetch_models import ROOT

VOICE = ROOT / "artifacts/formant-v2"
CAND = ROOT / "artifacts/formant-ar8"
GRAPHS = ["t2s_first_stage_decoder_fp32.onnx", "t2s_stage_decoder_fp32.onnx"]
PACKED = "t2s_shared_fp32.bin"
LOCATION = "ar-int8.bin"
LOGITS = "/ar_predict_layer/MatMul_output_0"


def unpack(w, source):
    data = {e.key: e.value for e in w.external_data}
    assert data["location"] == PACKED and w.data_type == T.FLOAT
    return (
        np.frombuffer(
            source, "<f2", count=int(data["length"]) // 4, offset=int(data["offset"]) // 2
        )
        .astype("<f4")
        .reshape(w.dims)
    )


def compress(group):
    CAND.mkdir(exist_ok=False)
    shutil.copytree(VOICE, CAND, dirs_exist_ok=True, ignore=shutil.ignore_patterns(*GRAPHS, PACKED))
    folder = CAND / "models"
    source = (VOICE / "models" / PACKED).read_bytes()
    offsets = {}
    with (folder / LOCATION).open("wb") as shared:
        for name in GRAPHS:
            model = onnx.load(VOICE / "models" / name, load_external_data=False)
            nodes = []
            for w in list(model.graph.initializer):
                if w.data_location != T.EXTERNAL:
                    continue
                weights = unpack(w, source)
                if weights.ndim != 2:
                    w.CopyFrom(numpy_helper.from_array(weights, w.name))
                    continue
                grouped = weights.reshape(weights.shape[0], -1, group) if group else weights
                scale = np.maximum(np.max(abs(grouped), axis=-1) / 127, 1e-9).astype("<f4")
                q = np.rint(grouped / scale[..., None]).clip(-127, 127).astype(np.int8)
                qname = w.name + ".int8"
                if qname not in offsets:
                    offsets[qname] = shared.tell()
                    shared.write(q.tobytes())
                qt = numpy_helper.from_array(q, qname)
                # The two decoders refer to the very same S1 checkpoint matrices.
                onnx.external_data_helper.set_external_data(qt, LOCATION, offsets[qname], q.nbytes)
                qt.ClearField("raw_data")
                model.graph.initializer.remove(w)
                model.graph.initializer.append(qt)
                if group:
                    model.graph.initializer.extend(
                        [
                            numpy_helper.from_array(scale[..., None], w.name + ".scale"),
                            numpy_helper.from_array(
                                np.array(weights.shape, np.int64), w.name + ".shape"
                            ),
                        ]
                    )
                    nodes.extend(
                        [
                            helper.make_node("Cast", [qt.name], [w.name + ".float"], to=T.FLOAT),
                            helper.make_node(
                                "Mul", [w.name + ".float", w.name + ".scale"], [w.name + ".groups"]
                            ),
                            helper.make_node(
                                "Reshape", [w.name + ".groups", w.name + ".shape"], [w.name]
                            ),
                        ]
                    )
                else:
                    model.graph.initializer.append(
                        numpy_helper.from_array(scale, w.name + ".scale")
                    )
                    nodes.append(
                        helper.make_node(
                            "DequantizeLinear", [qt.name, w.name + ".scale"], [w.name], axis=0
                        )
                    )
            original = list(model.graph.node)
            del model.graph.node[:]
            model.graph.node.extend(nodes + original)
            onnx.save(model, folder / name)
    manifest = CAND / "manifest.json"
    obj = json.loads(manifest.read_text(encoding="utf-8"))
    for row in obj["models"]:
        if row["file"].split("/")[-1] in GRAPHS:
            row["weight_format"] = "int8"
            row["sha256"] = hashlib.sha256((CAND / row["file"]).read_bytes()).hexdigest()
    manifest.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def probe(voice, name, baseline):
    m = onnx.load(voice / "models" / name, load_external_data=False)
    if baseline:
        raw = (voice / "models" / PACKED).read_bytes()
        for w in m.graph.initializer:
            if w.data_location == T.EXTERNAL:
                w.CopyFrom(numpy_helper.from_array(unpack(w, raw), w.name))
    else:
        onnx.external_data_helper.load_external_data_for_model(m, str(voice / "models"))
    m.graph.output.append(helper.make_tensor_value_info(LOGITS, T.FLOAT, [1, 1025]))
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 4
    return ort.InferenceSession(m.SerializeToString(), opt, providers=["CPUExecutionProvider"])


def assess(group):
    pairs = [
        [probe(v, name, isbase) for v, isbase in [(VOICE, True), (CAND, False)]] for name in GRAPHS
    ]
    rows = []
    for i in range(3):
        d = ROOT / "artifacts/v2-captures" / str(3 + i)
        x = np.fromfile(d / "x.bin", "<f4").reshape(1, -1, 512)
        prompts = np.fromfile(d / "prompts.bin", "<i8")[None]
        forced = np.load(ROOT / f"artifacts/reference/semantic-{i}.npy").ravel()
        feeds = [dict(x=x, prompts=prompts)] * 2
        for step in range(9):
            values = []
            for k, session in enumerate(pairs[int(step > 0)]):
                outputs = dict(
                    zip([a.name for a in session.get_outputs()], session.run(None, feeds[k]))
                )
                values.append(outputs[LOGITS].ravel())
                y = outputs["y"]
                y[0, -1] = forced[step]
                feeds[k] = {
                    "iy": y,
                    "iy_emb": outputs["y_emb"],
                    **{
                        key.replace("present_", "past_"): v
                        for key, v in outputs.items()
                        if key.startswith("present_")
                    },
                }
            a, b = values
            rank = np.argsort(a)
            gap = float(a[rank[-1]] - a[rank[-2]])
            rows.append(
                dict(
                    phrase=i,
                    step=step,
                    rel=float(np.linalg.norm(a - b) / np.linalg.norm(a)),
                    overlap=len(set(rank[-5:]) & set(np.argsort(b)[-5:])),
                    top_match=int(a.argmax()) == int(b.argmax()),
                    baseline_margin=gap,
                )
            )
    result = dict(
        bytes=sum((CAND / "models" / f).stat().st_size for f in [LOCATION, *GRAPHS]),
        sha256=hashlib.sha256((CAND / "models" / LOCATION).read_bytes()).hexdigest(),
        teacher_forcing=rows,
        stage_pass=all(
            r["rel"] <= 0.025
            and r["overlap"] >= 4
            and (r["top_match"] or r["baseline_margin"] <= 0.1)
            for r in rows
        ),
    )
    name = f"ar-int8-g{group}.json" if group else "ar-int8.json"
    (ROOT / "artifacts/quant" / name).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        "AR INT8",
        result["bytes"],
        "max logit error",
        max(r["rel"] for r in rows),
        "min overlap",
        min(r["overlap"] for r in rows),
        "pass",
        result["stage_pass"],
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", type=int, choices=[0, 32], default=0)
    group = parser.parse_args().group
    if group:
        CAND = CAND.with_name(f"formant-ar8-g{group}")
    compress(group)
    assess(group)
