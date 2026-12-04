"""Fetch the public GPT-SoVITS v2 base and Chinese frontend into the workspace."""

import hashlib
import msvcrt
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = "lj1995/GPT-SoVITS/resolve/8f8857563c040d542de108a2c18b0425abd6c9c5"
GENIE = "High-Logic/Genie/resolve/52b17272e0b7032415e85ad37b551db2386b1810"
FILES = [
    (
        BASE,
        "gsv-v2final-pretrained/s1bert25hz-5kh-longer-epoch=12-step=369668.ckpt",
        "732f94e63b148066e24c7f9d2637f3374083e637635f07fbdb695dee20ddbe1f",
    ),
    (
        BASE,
        "gsv-v2final-pretrained/s2G2333k.pth",
        "924fdccaa3c574bf139c25c9759aa1ed3b3f99e19a7c529ee996c2bc17663695",
    ),
    (
        GENIE,
        "GenieData/chinese-hubert-base/chinese-hubert-base.onnx",
        "f517f4270ed864fd84594662838c581b63ff4178f73572882e3737c4dacd68ac",
    ),
    (
        GENIE,
        "GenieData/chinese-hubert-base/chinese-hubert-base_weights_fp16.bin",
        "83abf6483f49d51fa4da5634c7131a2670f01da96b94263cafdb564d24e92cea",
    ),
    (
        GENIE,
        "GenieData(Optional)/RoBERTa/RoBERTa.onnx",
        "a1903ece48e4f119e8b12cf38429999f81c043eaba8978508ddf5964409cb392",
    ),
    (
        GENIE,
        "GenieData(Optional)/RoBERTa/roberta_tokenizer/vocab.txt",
        "ca4f9781030019ab9b253c6dcb8c7878b6dc87a5",
    ),
]


def fetch(entry, directory=None):
    _, name, _ = entry
    target = (directory or ROOT / ".cache" / "models") / name
    target.parent.mkdir(parents=True, exist_ok=True)
    # Overlapping resume attempts must never write to the same partial download.
    with target.with_suffix(target.suffix + ".lock").open("a+b") as lock:
        lock.seek(0)
        while True:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except PermissionError:
                time.sleep(1)
        fetch_locked(entry, target)


def fetch_locked(entry, target):
    repo, name, expected = entry
    partial = target.with_suffix(target.suffix + ".part")
    source = target if target.exists() else partial
    if source == partial:
        subprocess.run(
            [
                "curl.exe",
                "--fail",
                "--location",
                "--silent",
                "--show-error",
                "--retry",
                "3",
                "--retry-all-errors",
                "--connect-timeout",
                "20",
                "--speed-limit",
                "512",
                "--speed-time",
                "90",
                "--continue-at",
                "-",
                "--output",
                str(partial),
                f"https://huggingface.co/{repo}/{name}",
            ],
            check=True,
        )
    if len(expected) == 40:  # HF git blob ID for this small non-LFS file
        digest = hashlib.sha1(
            f"blob {source.stat().st_size}\0".encode() + source.read_bytes()
        ).hexdigest()
    else:
        with source.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected:
        raise ValueError(f"Digest mismatch for {source}: {digest}")
    if source == partial:
        partial.replace(target)
    print(f"PASS {name} {target.stat().st_size}", flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(fetch, FILES))
