"""Measure physical OpenVINO execution with real text and captured semantic inputs."""

import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np
import openvino as ov


def sample(compiled, inputs, runs, profiling):
    request = compiled.create_infer_request()
    rows = []
    for _ in range(runs + 1):
        start = time.perf_counter()
        for name, array in inputs.items():
            request.set_tensor(name, ov.Tensor(array, shared_memory=True))
        bound = time.perf_counter()
        request.infer()
        ready = time.perf_counter()
        for i in range(len(compiled.outputs)):
            _ = request.get_output_tensor(i).data.copy()
        copied = time.perf_counter()
        rows.append([1000 * (bound - start), 1000 * (ready - bound), 1000 * (copied - ready)])
    durations = [statistics.median(run[i] for run in rows[1:]) for i in range(3)]
    profile = sorted(
        (
            dict(
                name=n.node_name,
                type=n.node_type,
                ms=n.real_time.total_seconds() * 1000,
                status=str(n.status),
            )
            for n in (request.get_profiling_info() if profiling else [])
        ),
        key=lambda n: -n["ms"],
    )
    return dict(
        binding_ms=durations[0],
        infer_and_sync_ms=durations[1],
        output_copy_ms=durations[2],
        profiling_counters=len(profile),
        top_last_run=profile[:8],
    )


def run(package, capture, output, runs):
    models = package / "voice/models"
    vocab = (models / "vocab.txt").read_text(encoding="utf-8").splitlines()
    text = "重庆的银行今天几点开门？"
    ids = [101, *(vocab.index(c) for c in text), 102]

    def pad(seq):
        return np.array([seq + [0] * (64 - len(seq))], dtype=np.int64)

    text_data = dict(
        input_ids=pad(ids),
        attention_mask=pad([1] * len(ids)),
        token_type_ids=np.zeros((1, 64), dtype=np.int64),
    )
    core = ov.Core()
    evidence = {}
    for target, file in [("NPU", "roberta.onnx"), ("GPU", "t2s_encoder_fp32.onnx")]:
        start = time.perf_counter()
        model = core.read_model(models / file)
        read_ms = (time.perf_counter() - start) * 1000
        profile_key = str(ov.properties.enable_profiling)
        settings = {profile_key: True}
        if target == "NPU":
            model.reshape({i: [1, 64] for i in model.inputs})
            inputs = {p.any_name: text_data[p.any_name] for p in model.inputs}
        else:
            settings["INFERENCE_PRECISION_HINT"] = "f32"
            inputs = {}
            for p in model.inputs:
                name = p.any_name
                dtype = np.int64 if p.element_type == ov.Type.i64 else np.float32
                shape = list(map(int, (capture / (name + ".shape")).read_text().split()))
                inputs[name] = np.fromfile(capture / (name + ".bin"), dtype=dtype).reshape(shape)
        start = time.perf_counter()
        blocking_property = None
        try:
            compiled = core.compile_model(model, target, settings)
        except RuntimeError as error:
            if profile_key not in str(error):
                raise
            blocking_property = str(error).strip().splitlines()[-1]
            del settings[profile_key]
            compiled = core.compile_model(model, target, settings)
        compilation_ms = (time.perf_counter() - start) * 1000
        actual = compiled.get_property("EXECUTION_DEVICES")
        if isinstance(actual, str):
            actual = [actual]
        assert len(actual) == 1 and actual[0].startswith(target), actual
        evidence[target] = dict(
            actual=actual,
            device=core.get_property(target, "FULL_DEVICE_NAME"),
            model=file,
            read_ms=read_ms,
            compilation_ms=compilation_ms,
            profiling_unavailable=blocking_property,
            **sample(compiled, inputs, runs, blocking_property is None),
        )
    output.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("capture", type=Path, help="One real input folder from StageGate")
    parser.add_argument("output", type=Path)
    parser.add_argument("--runs", type=int, default=12)
    args = parser.parse_args()
    run(args.package.resolve(), args.capture.resolve(), args.output, args.runs)
