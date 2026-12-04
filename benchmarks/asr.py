"""Local Whisper-small check. Raw transcripts retained for pronunciation review."""

import argparse
import json
import re
import wave
import numpy as np
from scipy.signal import resample_poly
from pathlib import Path

from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parents[1]


def edit(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    asr = WhisperModel(
        str(ROOT / ".cache/asr"),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        local_files_only=True,
    )
    rows = json.loads((args.directory / "report.json").read_text(encoding="utf-8"))
    for i, r in enumerate(rows):
        with wave.open(str(args.directory / f"{i}.wav"), "rb") as source:
            assert (source.getframerate(), source.getnchannels(), source.getsampwidth()) == (
                32000,
                1,
                2,
            )
            pcm = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
        seg, _ = asr.transcribe(
            resample_poly(pcm.astype("float32") / 32768, 1, 2),
            language="zh",
            beam_size=5,
            initial_prompt="以下为简体中文。",
            condition_on_previous_text=False,
            temperature=0,
        )
        s = "".join(x.text for x in seg)

        def norm(t):
            return re.sub(r"[^\w]", "", t)

        expected = norm(r["text"])
        r.update(transcript=s, edits=edit(expected, norm(s)), characters=len(expected))
        print(i, r["text"], s, r["edits"], flush=True)
    target = args.directory / "asr.json"
    target.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
