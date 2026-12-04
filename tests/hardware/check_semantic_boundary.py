"""Trace real AR draws and compare the native waveform input with the upstream suffix rule."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import openvino

from tools.conversion.fetch_models import ROOT


def check(voice):
    # Packed FP16 sessions are expanded inside the SDK and bypass its session factory.
    # Materialize the identical expanded weights so the test factory can observe the draws.
    shared = "t2s_shared_fp32.bin"
    with tempfile.TemporaryDirectory(dir=ROOT / "artifacts", prefix="decoder-trace-") as trial:
        dest = Path(trial)
        shutil.copytree(
            voice,
            dest,
            dirs_exist_ok=True,
            copy_function=os.link,
            ignore=shutil.ignore_patterns(shared, "manifest.json"),
        )
        np.fromfile(voice / "models" / shared, "<f2").astype("<f4").tofile(dest / "models" / shared)
        manifest = json.loads((voice / "manifest.json").read_bytes())
        rows = [
            r
            for r in manifest["models"]
            if r["role"] in ("t2s_first_stage_decoder", "t2s_stage_decoder")
        ]
        assert len(rows) == 2 and all(
            r.get("weight_format", manifest["weight_format"]) == "fp16" for r in rows
        )
        for row in rows:
            row["weight_format"] = "fp32"
        (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        env = dict(
            os.environ,
            PATH=str(Path(openvino.__file__).parent / "libs") + os.pathsep + os.environ["PATH"],
        )
        subprocess.run([ROOT / "build/Release/StageGate.exe", dest, "--trace"], env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("voice", type=Path)
    check(parser.parse_args().voice)
