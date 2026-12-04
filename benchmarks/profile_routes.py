"""Run matched seeded PCM, timing and CPU/memory checks in independent processes."""

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import psutil

from tests.integration.check_gui import wait
from tests.integration.check_http import measure
from tests.integration.check_stream import (
    COMPLETE,
    EXPORTING,
    GENERATING,
    LOADING,
    READY,
    TEXT,
    State,
    configure,
)
from benchmarks.seeded_speech import seeded_stage


def worker(root, folder, mode):
    import ctypes as c

    process = psutil.Process()
    dll = configure(root)
    core = dll.em_create()
    assert core

    def state():
        s = State()
        assert dll.em_snapshot(core, c.byref(s)) == 1
        return s

    def after(flag):
        return wait(lambda: s if not (s := state()).flags & flag else None, 180)

    def cpu():
        times = process.cpu_times()
        return times.user + times.system

    try:
        t0 = time.perf_counter()
        c0 = cpu()
        assert dll.em_load(core, bytes(str(root / "files.json"), "utf-8"), mode != "cpu") == 1
        s = after(LOADING)
        assert s.flags & READY, s.message
        ready_s = time.perf_counter() - t0
        ready_cpu_s = cpu() - c0
        rows = []
        for i, phrase in enumerate(["欢迎使用 Intel 电脑。", TEXT, "好！"]):
            c0 = cpu()
            assert dll.em_generate(core, phrase.encode(), 0, 1.0, 0) == 1
            s = after(GENERATING)
            cpu_s = cpu() - c0
            assert s.flags & COMPLETE, s.message
            path = folder / f"{i}.wav"
            assert dll.em_export(core, str(path).encode()) == 1
            done = after(EXPORTING)
            assert path.is_file(), done.message
            wav = path.read_bytes()
            rows.append(
                dict(
                    first_s=s.first_pcm_us / 1e6,
                    wall_s=s.synthesis_us / 1e6,
                    cpu_s=cpu_s,
                    segments=s.segments,
                    sha256=hashlib.sha256(wav).hexdigest(),
                    **measure(wav),
                )
            )
        report = dict(
            ready_s=ready_s,
            ready_cpu_s=ready_cpu_s,
            rows=rows,
            peak_wset=process.memory_info().peak_wset,
            npu=s.npu_runs,
            gpu=s.gpu_runs,
            fallback=s.fallback.decode(errors="replace"),
        )
        (folder / "run.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    finally:
        dll.em_destroy(core)


TRIALS = {
    "copy4": ("intel", {"KV_COPY": "1"}),
    "move4": ("intel", {}),
    "move2": ("intel", {"ORT_THREADS": "2"}),
    "move6": ("intel", {"ORT_THREADS": "6"}),
    "bind4": ("intel", {"ORT_BINDING": "1"}),
    "cpu": ("cpu", {}),
    "gpu": ("gpu", {}),
    "npu": ("npu", {}),
}


def compare(package, output, trials, repeats):
    output.mkdir(parents=True, exist_ok=False)
    totals = {trial: [] for trial in trials}
    prefix = "MANBOLIZE_" if (package / "ManbolizeCore.dll").is_file() else "EASYMANBO_"
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        stage = Path(scratch)
        for route in {TRIALS[trial][0] for trial in trials}:
            root = stage / route
            seeded_stage(package, root, 4177)
            if route in ("gpu", "npu"):
                missing = "npu" if route == "gpu" else "gpu"
                (root / f"openvino_intel_{missing}_plugin.dll").unlink()
        for repeat in range(repeats):
            for trial in trials if repeat % 2 == 0 else reversed(trials):
                mode, settings = TRIALS[trial]
                folder = output / f"{trial}-{repeat + 1}"
                folder.mkdir()
                env = {
                    k: v
                    for k, v in os.environ.items()
                    if not k.startswith(("MANBOLIZE_", "EASYMANBO_"))
                }
                env.update(
                    {prefix + option: value for option, value in settings.items()},
                    PATH=str(Path(os.environ["WINDIR"]) / "System32"),
                )
                env[prefix + "PROFILE"] = str(folder / "stages.ndjson")
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "benchmarks.profile_routes",
                        str(stage / mode),
                        str(folder),
                        "--worker",
                        mode,
                    ],
                    env=env,
                    check=True,
                    timeout=250,
                )
                report = json.loads((folder / "run.json").read_bytes())
                totals[trial].append(report)
                print(
                    trial,
                    repeat + 1,
                    [round(row["wall_s"], 3) for row in report["rows"]],
                    flush=True,
                )
    summary = {}
    for trial, reports in totals.items():
        summary[trial] = {
            label: [statistics.median(run["rows"][i][label] for run in reports) for i in range(3)]
            for label in ["first_s", "wall_s", "cpu_s", "seconds"]
        }
        summary[trial]["peak_wset"] = max(run["peak_wset"] for run in reports)
        summary[trial]["hashes"] = [run["rows"][i]["sha256"] for i in range(3) for run in reports]
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("package", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--worker", choices=["cpu", "intel", "gpu", "npu"])
    p.add_argument("--trials", choices=TRIALS, nargs="+", default=["move4"])
    p.add_argument("--repeats", type=int, default=2)
    a = p.parse_args()
    if a.worker:
        worker(a.package, a.output, a.worker)
    else:
        compare(a.package.resolve(), a.output.resolve(), a.trials, a.repeats)
