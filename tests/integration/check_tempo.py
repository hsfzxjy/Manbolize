"""Measure tempo with a fixed tone and the same real Mambo waveform at every rate."""

import argparse
import ctypes as c
import json
import wave
from pathlib import Path

import numpy as np

from tests.integration.check_http import ROOT


def run(source, text, out, library):
    api = c.CDLL(str(library.resolve()))
    shortp = c.POINTER(c.c_short)
    for name, result, args in [
        ("CreateStream", c.c_void_p, [c.c_int, c.c_int]),
        ("DestroyStream", None, [c.c_void_p]),
        ("SetSpeed", None, [c.c_void_p, c.c_float]),
        ("SetQuality", None, [c.c_void_p, c.c_int]),
        ("WriteShortToStream", c.c_int, [c.c_void_p, shortp, c.c_int]),
        ("FlushStream", c.c_int, [c.c_void_p]),
        ("SamplesAvailable", c.c_int, [c.c_void_p]),
        ("ReadShortFromStream", c.c_int, [c.c_void_p, shortp, c.c_int]),
    ]:
        fn = getattr(api, "sonic" + name)
        fn.restype, fn.argtypes = result, args

    def apply(samples, rate):
        if rate == 1.0:
            return samples
        stream = api.sonicCreateStream(32000, 1)
        assert stream
        chunks = []
        try:
            api.sonicSetSpeed(stream, rate)
            api.sonicSetQuality(stream, 1)
            for start in range(0, len(samples), 4096):
                chunk = samples[start : start + 4096]
                assert api.sonicWriteShortToStream(stream, chunk.ctypes.data_as(shortp), len(chunk))
                if start + len(chunk) == len(samples):
                    assert api.sonicFlushStream(stream)
                n = api.sonicSamplesAvailable(stream)
                if n:
                    buf = np.empty(n, dtype="<i2")
                    assert api.sonicReadShortFromStream(stream, buf.ctypes.data_as(shortp), n) == n
                    chunks.append(buf)
        finally:
            api.sonicDestroyStream(stream)
        return np.concatenate(chunks)

    out.mkdir(parents=True, exist_ok=False)
    with wave.open(str(source), "rb") as w:
        assert (w.getframerate(), w.getsampwidth(), w.getnchannels()) == (32000, 2, 1)
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    tone = np.rint(12000 * np.sin(2 * np.pi * 220 * np.arange(96000) / 32000)).astype("<i2")
    rows = []
    for index, rate in enumerate((0.75, 0.90, 1.0, 1.10, 1.25, 1.50)):
        probe = apply(tone, rate)[3200:-3200].astype(float)
        crossings = np.flatnonzero((probe[:-1] < 0) & (probe[1:] >= 0))
        hz = 32000 / np.mean(np.diff(crossings))
        audio = apply(samples, rate)
        error = abs(len(audio) * rate / len(samples) - 1)
        assert abs(hz - 220) < 1 and error < 0.02, (rate, hz, error)
        with wave.open(str(out / f"{index}.wav"), "wb") as w:
            w.setparams((1, 2, 32000, 0, "NONE", "not compressed"))
            w.writeframes(audio.tobytes())
        rows.append(
            dict(
                text=text,
                speed=rate,
                seconds=len(audio) / 32000,
                relative_duration_error=error,
                tone_hz=hz,
            )
        )
    (out / "report.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print([(r["speed"], round(r["seconds"], 3), round(r["tone_hz"], 2)) for r in rows])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("text")
    parser.add_argument("out", type=Path)
    parser.add_argument("--library", type=Path, default=ROOT / "build/Release/TempoProbe.dll")
    args = parser.parse_args()
    run(args.source, args.text, args.out, args.library)
