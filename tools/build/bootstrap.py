"""Fetch immutable build dependencies into .cache. Never installs a system component."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import zipfile

from tools.conversion.inputs import MAMBO

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache"
REPOS = [
    *MAMBO["source_revisions"],
    ("reference", "RVC-Boss/GPT-SoVITS", "6d51ffceafbf240145619af4c92408a6e54b7924"),
]
HTTP = "https://raw.githubusercontent.com/yhirose/cpp-httplib/22a57ffeba9f319d529ae8a1380773eaee591678/"


def retrieve(url, path, sha):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    if not path.exists():
        subprocess.run(
            [
                "curl.exe",
                "-fLsS",
                "--retry",
                "3",
                "--connect-timeout",
                "20",
                "-C",
                "-",
                "-o",
                part,
                url,
            ],
            check=True,
        )
    src = path if path.exists() else part
    with src.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != sha:
            raise ValueError(f"Unexpected digest for {src}")
    if src == part:
        part.replace(path)


def bootstrap(installer, *, voice=True):
    sonic = "https://raw.githubusercontent.com/waywardgeek/sonic/b93885dcb70aae50c6f76b0fe4e0868f029a077e/"
    for filename, sha in {
        "sonic.c": "4a21d8086f844e3e68cb4f85961623a69d35da8ca93cf6ea704ccd125e64eaf5",
        "sonic.h": "a2fc087b68c25141e2fb7ab56e71b111bee79cf311fcc850d492eb574c0eeffe",
        "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    }.items():
        retrieve(sonic + filename, CACHE / "sonic" / filename, sha)
    for name, repo, pin in REPOS:
        if name == "reference-v2" and not voice:
            continue
        p = CACHE / name
        if not p.exists():
            subprocess.run(["git", "init", "-q", p], check=True)
        have = subprocess.run(
            ["git", "-C", p, "rev-parse", "--verify", "HEAD"], capture_output=True, text=True
        )
        if not have.returncode and have.stdout.strip() != pin:
            raise RuntimeError(f"Preserving existing checkout at {p}: expected {pin}")
        if not have.returncode:
            subprocess.run(["git", "-C", p, "diff", "--exit-code", "HEAD", "--"], check=True)
        if have.returncode:
            subprocess.run(
                ["git", "-C", p, "fetch", "--depth", "1", f"https://github.com/{repo}.git", pin],
                check=True,
            )
            subprocess.run(["git", "-C", p, "checkout", "--detach", "FETCH_HEAD"], check=True)
    retrieve(
        HTTP + "httplib.h",
        CACHE / "http/httplib.h",
        "f2505ecaf6e3148a4dea8be7e4edb5caf47ddfc02cc9edd7c75adca91476d05e",
    )
    retrieve(
        HTTP + "LICENSE",
        CACHE / "http/LICENSE",
        "4b45cbe16d7b71b89ae6127e26e0d90a029198ca5e958ad8e3d0b8bbed364d8b",
    )
    retrieve(
        "https://api.nuget.org/v3-flatcontainer/microsoft.ml.onnxruntime/1.31.0/microsoft.ml.onnxruntime.1.31.0.nupkg",
        CACHE / "ort.zip",
        "7e35fdb4f5adb62f01e60798e2e5ed05108f5fbbe1cca03fbcc37903cf7c5e3b",
    )
    with zipfile.ZipFile(CACHE / "ort.zip") as z:
        for name in z.namelist():
            if name.startswith("build/native/include/") or name in (
                "runtimes/win-x64/native/onnxruntime.dll",
                "runtimes/win-x64/native/onnxruntime.lib",
                "LICENSE",
                "ThirdPartyNotices.txt",
            ):
                z.extract(name, CACHE / "ort")
    if installer:
        retrieve(
            "https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip",
            CACHE / "nsis.zip",
            "ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8",
        )
        with zipfile.ZipFile(CACHE / "nsis.zip") as z:
            z.extractall(CACHE)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--installer", action="store_true")
    bootstrap(p.parse_args().installer)
