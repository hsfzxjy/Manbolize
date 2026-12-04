"""Exercise long manuscripts on the actual native HTTP service, including streamed UTF-8."""

import argparse
import http.client
import json
import time
from pathlib import Path
from tests.integration.check_http import measure, payload, request
from tests.integration.run_candidate import server

PARAGRAPH = "清晨，我沿着河边的小路去车站。卖早点的阿姨刚揭开锅盖，热气顺着窗沿往外冒。我买了两个包子，坐在长椅上等车。"
MANUSCRIPT = "\n".join([PARAGRAPH] * 11 + ["傍晚，我们终于到了家。"])


def wait_for_spools(out, ready, timeout, error):
    deadline = time.monotonic() + timeout
    while not ready(list(out.glob("Manbolize-*.tmp"))):
        if time.monotonic() >= deadline:
            raise AssertionError(error)
        time.sleep(0.1)


def check_disconnect(root, out):
    out.mkdir(parents=True, exist_ok=True)
    assert not list(out.glob("Manbolize-*.tmp")), "Use a fresh output directory"
    with server(root, out, "cpu") as (port, _, _):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            client.request(
                "POST",
                "/v1/audio/speech",
                ("山那边传来了歌声。\n" * 150).encode(),
                {"Content-Type": "text/plain"},
            )
            wait_for_spools(
                out, lambda files: len(files) >= 2, 30, "Text/audio spools never opened"
            )
            assert request(port, "POST", "/v1/audio/speech", payload("短句。", "mambo"))[0] == 429
        finally:
            client.close()
        wait_for_spools(out, lambda files: not files, 45, "Disconnected request retained spools")
        status, _, wav = request(port, "POST", "/v1/audio/speech", payload("又见面了。", "mambo"))
        assert status == 200, status
        print(
            "PASS client disconnect released spools and synthesis slot:", measure(wav), flush=True
        )


def long_post(port, data, content_type, suffix="", chunked=False):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3600)
    try:
        conn.request(
            "POST",
            "/v1/audio/speech" + suffix,
            data,
            {"Content-Type": content_type},
            encode_chunked=chunked,
        )
        res = conn.getresponse()
        body = res.read()
        assert res.status == 200, (res.status, body[:250])
        return body
    finally:
        conn.close()


def main(root, out):
    out.mkdir(parents=True, exist_ok=True)
    with server(root, out, "intel") as (port, _, _):
        assert len(MANUSCRIPT) > 500
        # The raw receiver must accept chunked transfers, a split UTF-8 scalar, and a file
        # larger than the JSON memory budget. Blank lines are silent.
        pieces = [b"\xef", b"\xbb\xbf", b"\n" * 65536]

        def upload():
            yield from pieces
            for _ in range(256):
                yield b"\n" * 65536
            for b in "清晨，河边的雾散了。".encode():
                yield bytes([b])

        raw = long_post(port, upload(), "text/plain; charset=utf-8", "?voice=mambo&speed=1.1", True)
        print("Raw upload:", measure(raw), flush=True)
        err = request(port, "POST", "/v1/audio/speech", b"a" * (16 * 1024 * 1024 + 1))
        assert err[0] == 413, err[:2]
        for data in [b"\xe6\x88", b"\0", b"\xef\xbb\xbf \r\n"]:
            assert (
                request(port, "POST", "/v1/audio/speech", data, {"Content-Type": "text/plain"})[0]
                == 400
            )
        before = json.loads(request(port, "GET", "/devices")[2])
        start = time.perf_counter()
        data = json.dumps(payload(MANUSCRIPT, "mambo"), ensure_ascii=False).encode() + b" " * 8192
        audio = long_post(port, data, "application/json")
        after = json.loads(request(port, "GET", "/devices")[2])
        (out / "manuscript.wav").write_bytes(audio)
        stats = dict(
            characters=len(MANUSCRIPT),
            seconds_elapsed=time.perf_counter() - start,
            **measure(audio),
            before=before,
            after=after,
        )
        (out / "long.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf8"
        )
        print(stats, flush=True)
        assert len(audio) > 44
        assert after["semantic_encoder_gpu_runs"] - before["semantic_encoder_gpu_runs"] >= 34, after
        assert after["roberta_npu_runs"] - before["roberta_npu_runs"] >= 34, after
        assert not after["fallback"], after


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("package", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--disconnect-only", action="store_true", help="Check CPU upload cancellation")
    a = p.parse_args()
    check = check_disconnect if a.disconnect_only else main
    check(a.package.resolve(), a.out.resolve())
