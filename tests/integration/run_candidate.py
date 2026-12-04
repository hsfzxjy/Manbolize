"""Launch a staged build with a clean PATH, exercise it and record hardware/size evidence."""

import argparse
from contextlib import contextmanager
import http.client
import json
import os
import socket
import subprocess
import time
from pathlib import Path

import psutil
from tests.integration.check_http import check, measure, payload, request


def snapshot(root):
    return {
        p.relative_to(root).as_posix(): p.stat().st_size for p in root.rglob("*") if p.is_file()
    }


@contextmanager
def server(root, out, mode):
    env = {
        "SystemRoot": os.environ["SystemRoot"],
        "WINDIR": os.environ["WINDIR"],
        "TEMP": str(out.resolve()),
        "TMP": str(out.resolve()),
        "PATH": os.path.join(os.environ["WINDIR"], "System32"),
    }
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    start = time.perf_counter()
    executable = root / "Manbolize.exe"
    if not executable.is_file():
        # Keep the retained pre-rebrand packages usable for paired benchmarks.
        executable = root / "EasyManbo.exe"
    with subprocess.Popen(
        [executable, "--serve", "--" + mode, "--port", str(port)],
        env=env,
        cwd=out,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as child:
        try:
            process = psutil.Process(child.pid)
            ready = False
            while child.poll() is None and time.perf_counter() - start < 150:
                try:
                    ready = request(port, "GET", "/health")[0] == 200
                except OSError:
                    pass
                if ready:
                    break
                time.sleep(0.15)
            if not ready:
                raise RuntimeError(f"Failed startup, process status {child.poll()}")
            cold = time.perf_counter() - start
            yield port, process, cold
        finally:
            if child.poll() is None:
                child.terminate()


def run(root, out, mode):
    voice = json.loads((root / "voice/manifest.json").read_text(encoding="utf-8"))["name"]
    before = snapshot(root)
    out.mkdir(parents=True, exist_ok=True)
    with server(root, out, mode) as (port, process, cold):
        if (root / "Manbolize.exe").is_file():
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                connection.request("GET", "/health")
                assert connection.getresponse().getheader("Server") == "Manbolize"
            finally:
                connection.close()
        initial = json.loads(request(port, "GET", "/devices")[2])
        check(port, out, voice)
        for index, text in enumerate(["今天是2026年12月2日。", "欢迎使用 Intel 电脑。", "好！"]):
            status, _, audio = request(port, "POST", "/v1/audio/speech", payload(text, voice))
            assert status == 200, (text, status, audio[:200])
            print("edge", text, measure(audio), flush=True)
            (out / f"edge-{index}.wav").write_bytes(audio)
        last = json.loads(request(port, "GET", "/devices")[2])
        if mode == "intel":
            assert (
                last["roberta_npu_runs"] > initial["roberta_npu_runs"]
                and last["semantic_encoder_gpu_runs"] > 0
            ), last
            assert not last["fallback"], last
        result = dict(
            mode=mode,
            ready_s=cold,
            peak_working_set=process.memory_info().peak_wset,
            installed_bytes=sum(before.values()),
            app_directory_changes={},
            devices=last,
        )
    after = snapshot(root)
    result["app_directory_changes"] = {
        f: after.get(f, 0) - before.get(f, 0)
        for f in after.keys() | before.keys()
        if after.get(f) != before.get(f)
    }
    (out / "run.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("package", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--mode", choices=["cpu", "intel"], default="intel")
    a = p.parse_args()
    run(a.package.resolve(), a.out.resolve(), a.mode)
