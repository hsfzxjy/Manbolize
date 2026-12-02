"""Test the live loopback instance from a separate process, including real contention."""

import argparse
import concurrent.futures
import http.client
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


def payload(text):
    return {"model": "gpt-sovits", "voice": "formant", "input": text}


def measure(audio):
    with wave.open(io.BytesIO(audio)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (32000, 1, 2)
        a = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)
    assert len(a) > 3200 and np.std(a) > 50
    return dict(
        seconds=len(a) / 32000, peak=float(abs(a).max()), clip=float(np.mean(abs(a) >= 32766))
    )


def check(port, out):
    out.mkdir(parents=True, exist_ok=True)
    for path in ["health", "v1/models", "v1/voices", "devices"]:
        status, _, body = request(port, "GET", "/" + path)
        assert status == 200, (path, status, body)
        print(path, json.loads(body), flush=True)
    path = "/v1/audio/speech"
    tests = [
        (b"{", {}, 400),
        (b"\xff", {}, 400),
        ({}, {}, 400),
        (payload(" "), {}, 400),
        (payload("你好") | {"model": "other"}, {}, 404),
        (payload("你好") | {"voice": "other"}, {}, 404),
        (payload("你好") | {"speed": 1.5}, {}, 400),
        (payload("你好") | {"response_format": "mp3"}, {}, 400),
        (payload("你好"), {"Content-Type": "text/plain"}, 415),
        (payload("很" * 501), {}, 413),
        (b"x" * 8300, {}, 413),
        (payload("你好"), {"Host": "example.invalid"}, 403),
        (payload("你好"), {"Origin": "https://example.invalid"}, 403),
    ]
    for data, headers, expected in tests:
        status, _, body = request(port, "POST", path, data, headers)
        assert status == expected, (status, body, expected)
        assert {"message", "type", "code"} <= json.loads(body)["error"].keys(), body
    print("PASS", len(tests), "invalid requests", flush=True)
    rows = []
    for index, text in enumerate(TEXTS):
        start = time.perf_counter()
        status, kind, audio = request(port, "POST", path, payload(text))
        assert status == 200 and kind == "audio/wav", (status, audio[:200])
        meta = measure(audio)
        meta.update(text=text, wall_s=time.perf_counter() - start)
        meta["rtf"] = meta["wall_s"] / meta["seconds"]
        (out / f"{index}.wav").write_bytes(audio)
        rows.append(meta)
        print(meta, flush=True)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda _: request(port, "POST", path, payload(TEXTS[2])), range(2)))
    assert sorted(r[0] for r in replies) == [200, 429], [r[0] for r in replies]
    (out / "report.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("PASS bounded contention", json.loads(request(port, "GET", "/devices")[2]), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=9880)
    p.add_argument("--out", type=Path, default=ROOT / "artifacts/http")
    args = p.parse_args()
    check(args.port, args.out)
