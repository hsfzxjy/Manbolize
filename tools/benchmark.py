"""Repeat GUI-engine HTTP requests on explicit and missing-plugin CPU/Intel routes."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import statistics
import time

from check_http import TEXTS, measure, payload, request
from run_candidate import server

LONG = (
    "站台上的广播响了。旅客们收起雨伞，沿着蓝色的标记走向东门。"
    "下午三点十分，开往重庆的列车准时进站。请把行李放稳，照顾好同行的小朋友。"
)


def run(package, out, modes, repeats):
    voice = json.loads((package / "voice/manifest.json").read_text(encoding="utf-8"))["name"]
    out.mkdir(parents=True, exist_ok=False)
    for mode in modes:
        folder = out / mode
        folder.mkdir()
        root = package
        if mode in ("gpu", "npu"):
            # Simulate one absent device plugin using a separate app directory.
            missing = "npu" if mode == "gpu" else "gpu"
            excluded = f"openvino_intel_{missing}_plugin.dll"
            root = folder / "package"
            for file in package.rglob("*"):
                if file.is_file() and file.name != excluded:
                    dest = root / file.relative_to(package)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    os.link(file, dest)
        rows = []
        with server(root, folder, "cpu" if mode == "cpu" else "intel") as (port, process, ready):
            for rep in range(repeats):
                for i, text in enumerate(TEXTS):
                    start = time.perf_counter()
                    status, _, audio = request(
                        port, "POST", "/v1/audio/speech", payload(text, voice)
                    )
                    assert status == 200, (status, audio[:200])
                    wall = time.perf_counter() - start
                    meta = measure(audio)
                    assert 0.5 <= meta["seconds"] <= 14 and meta["clip"] < 0.001, meta
                    rows.append(
                        dict(text=text, repeat=rep, wall=wall, rtf=wall / meta["seconds"], **meta)
                    )
                    (folder / f"{len(rows) - 1}.wav").write_bytes(audio)
            start = time.perf_counter()
            status, _, audio = request(port, "POST", "/v1/audio/speech", payload(LONG, voice))
            assert status == 200, (status, audio[:200])
            long = measure(audio)
            assert 9 < long["seconds"] < 70 and long["clip"] < 0.001, long
            long.update(text=LONG, wall=time.perf_counter() - start)
            (folder / "long.wav").write_bytes(audio)
            device = json.loads(request(port, "GET", "/devices")[2])
            rtf = [r["rtf"] for r in rows]
            result = dict(
                mode=mode,
                ready_s=ready,
                rtfs=[min(rtf), statistics.median(rtf), max(rtf)],
                peak_working_set=process.memory_info().peak_wset,
                devices=device,
                manifest_sha256=hashlib.sha256((root / "files.json").read_bytes()).hexdigest(),
                long=long,
            )
            (folder / "report.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            (folder / "summary.json").write_text(
                json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(mode, result, flush=True)
            assert (device["roberta_npu_runs"] > 0) == (mode in ("npu", "intel")), device
            assert (device["semantic_encoder_gpu_runs"] > 0) == (mode in ("gpu", "intel")), device
            assert bool(device["fallback"]) == (mode in ("gpu", "npu")), device


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("package", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument(
        "--modes",
        nargs="+",
        choices=["cpu", "intel", "gpu", "npu"],
        default=["cpu", "intel", "gpu", "npu"],
    )
    p.add_argument("--repeats", type=int, default=3)
    a = p.parse_args()
    run(a.package.resolve(), a.output.resolve(), a.modes, a.repeats)
