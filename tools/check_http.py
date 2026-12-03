"""Test the live loopback instance from a separate process, including real contention."""

import argparse
import concurrent.futures
import http.client
from functools import partial
import io
import json
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TEXTS = [
    "重庆的银行今天几点开门？",
    "清晨，河边的雾散了。",
    "请在十二月二日下午三点，到车站的东门等我。",
]


def request(port, method, path, data=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=190)
    try:
        h = {"Content-Type": "application/json", **(headers or {})}
        body = json.dumps(data, ensure_ascii=False).encode() if isinstance(data, dict) else data
        c.request(method, path, body, headers=h)
        r = c.getresponse()
        return r.status, r.getheader("Content-Type"), r.read()
    finally:
        c.close()


def payload(text, voice="formant"):
    return {"model": "gpt-sovits", "voice": voice, "input": text}


def measure(audio):
    with wave.open(io.BytesIO(audio)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (32000, 1, 2)
        a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)
    assert len(a) > 3200 and np.std(a) > 50
    return dict(
        seconds=len(a) / 32000, peak=float(abs(a).max()), clip=float(np.mean(abs(a) >= 32766))
    )


def check(port, out, voice="formant"):
    body_for = partial(payload, voice=voice)
    out.mkdir(parents=True, exist_ok=True)
    for path in ["health", "v1/models", "v1/voices", "devices"]:
        status, _, body = request(port, "GET", "/" + path)
        assert status == 200, (path, status, body)
        if path == "v1/voices":
            assert [v["id"] for v in json.loads(body)["voices"] if v["available"]] == [voice]
        print(path, json.loads(body), flush=True)
    path = "/v1/audio/speech"
    tests = [
        (b"{", {}, 400),
        (b"\xff", {}, 400),
        ({}, {}, 400),
        (body_for(" "), {}, 400),
        (body_for("你好") | {"model": "other"}, {}, 404),
        (body_for("你好") | {"voice": "other"}, {}, 404),
        (body_for("你好") | {"speed": 1.51}, {}, 400),
        (body_for("你好") | {"speed": 0.74}, {}, 400),
        (body_for("你好") | {"speed": "1.25"}, {}, 400),
        (body_for("你好") | {"response_format": "mp3"}, {}, 400),
        (body_for("你好"), {"Content-Type": "application/octet-stream"}, 415),
        (body_for("很" * 501) | {"voice": "missing"}, {}, 404),
        (b"x" * 8300, {}, 400),
        (body_for("你好"), {"Host": "example.invalid"}, 403),
        (body_for("你好"), {"Origin": "https://example.invalid"}, 403),
    ]
    for data, headers, expected in tests:
        status, _, body = request(port, "POST", path, data, headers)
        assert status == expected, (status, body, expected)
        assert {"message", "type", "code"} <= json.loads(body)["error"].keys(), body
    print("PASS", len(tests), "invalid requests", flush=True)
    rows = []
    for index, text in enumerate(TEXTS):
        start = time.perf_counter()
        status, kind, audio = request(port, "POST", path, body_for(text))
        assert status == 200 and kind == "audio/wav", (status, audio[:200])
        meta = measure(audio)
        meta.update(text=text, wall_s=time.perf_counter() - start)
        meta["rtf"] = meta["wall_s"] / meta["seconds"]
        (out / f"{index}.wav").write_bytes(audio)
        rows.append(meta)
        print(meta, flush=True)
    tempos = []
    for speed in (0.75, 1.50):
        status, kind, audio = request(port, "POST", path, body_for(TEXTS[1]) | {"speed": speed})
        assert status == 200 and kind == "audio/wav", (status, audio[:200])
        tempos.append(measure(audio))
        (out / f"speed-{speed:.2f}.wav").write_bytes(audio)
    assert tempos[0]["seconds"] > tempos[1]["seconds"], tempos
    print("Speed endpoints (0.75, 1.50)", tempos, flush=True)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        replies = list(
            pool.map(lambda _: request(port, "POST", path, body_for(TEXTS[2])), range(2))
        )
    assert sorted(r[0] for r in replies) == [200, 429], [r[0] for r in replies]
    (out / "report.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("PASS bounded contention", json.loads(request(port, "GET", "/devices")[2]), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=9880)
    p.add_argument("--out", type=Path, default=ROOT / "artifacts/http")
    p.add_argument("--voice", default="mambo")
    args = p.parse_args()
    check(args.port, args.out, args.voice)
