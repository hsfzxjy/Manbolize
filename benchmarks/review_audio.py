"""Create a local blind three-sentence A/B listening set and a separate answer key."""

import argparse
import hashlib
import json
from pathlib import Path
import random
import shutil


def prepare(baseline, candidate, out):
    out.mkdir(parents=True, exist_ok=False)
    reports = [
        json.loads((p / "report.json").read_text(encoding="utf-8")) for p in (baseline, candidate)
    ]
    texts = [item["text"] for item in reports[0]]
    assert texts == [item["text"] for item in reports[1]]
    rng = random.Random(142507)
    key = []
    lines = [
        "# 本地语音盲听",
        "",
        "使用同一副耳机和相同音量。请听每组 A 和 B，记录漏字、声调、停顿、重复或破音，选择 A、B 或无明显差异。完成后再查看 answer-key.json。",
        "",
    ]
    for i, text in enumerate(texts):
        order = [baseline, candidate]
        rng.shuffle(order)
        lines.append(f"## {text}\n")
        for label, folder in zip(("A", "B"), order):
            name = f"{i + 1}-{label}.wav"
            shutil.copyfile(folder / f"{i}.wav", out / name)
            key.append(
                dict(
                    file=name,
                    source=str(folder),
                    sha256=hashlib.sha256((out / name).read_bytes()).hexdigest(),
                )
            )
            lines.append(f"[{label}]({name})")
        lines.append("\n偏好及原因：\n")
    (out / "听评.md").write_text("\n".join(lines), encoding="utf-8")
    (out / "answer-key.json").write_text(
        json.dumps(key, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("baseline", "candidate", "out"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    prepare(a.baseline, a.candidate, a.out)
