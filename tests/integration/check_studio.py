"""Exercise the packaged Tauri WebView2 window and capture representative frames."""

import argparse
import base64
import ctypes as c
import json
import os
import socket
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

import psutil
import websocket
import win32gui

from tests.integration.check_gui import set_text, u, wait, windows
from tests.integration.check_http import measure, request
from tests.integration.check_long import MANUSCRIPT
from tests.integration.check_stream import TEXT


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def page(port):
    try:
        with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as response:
            return next(
                (
                    p["webSocketDebuggerUrl"]
                    for p in json.load(response)
                    if p["url"].startswith("http://tauri.localhost")
                ),
                None,
            )
    except OSError:
        return None


class WebView:
    def __init__(self, url):
        self.socket = websocket.create_connection(url, suppress_origin=True, timeout=15)
        self.seq = 0

    def call(self, method, **params):
        self.seq += 1
        self.socket.send(json.dumps(dict(id=self.seq, method=method, params=params)))
        while (message := json.loads(self.socket.recv())).get("id") != self.seq:
            pass
        assert "error" not in message, message
        return message["result"]

    def js(self, expression):
        result = self.call(
            "Runtime.evaluate",
            expression=expression,
            awaitPromise=True,
            returnByValue=True,
            userGesture=True,
        )
        assert "exceptionDetails" not in result, result
        return result["result"].get("value")

    def capture(self, out, name):
        # Wait for the live canvas and layout to reach the compositor.
        self.js(
            "new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))"
        )
        png = self.call("Page.captureScreenshot", format="png")["data"]
        (out / f"{name}.png").write_bytes(base64.b64decode(png))


def check(exe, out, shots=False, long=False):
    out.mkdir(parents=True, exist_ok=False)
    u.SetProcessDPIAware()
    debug, api = free_port(), free_port()
    env = dict(
        os.environ,
        PATH=str(Path(os.environ["WINDIR"]) / "System32"),
        WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=(
            f"--remote-debugging-port={debug} --remote-debugging-address=127.0.0.1"
        ),
    )
    # Give this test its own WebView2 instance so it cannot attach to an existing Studio.
    env["WEBVIEW2_USER_DATA_FOLDER"] = str(out / "webview")
    web = None
    with subprocess.Popen([exe], cwd=out, env=env) as proc:
        try:
            web = WebView(wait(lambda: page(debug), 35))
            js = web.js
            hwnd = wait(
                lambda: next(
                    (
                        h
                        for h, _ in windows(proc.pid)
                        if win32gui.GetWindowText(h) == "曼波话 Studio"
                    ),
                    None,
                )
            )

            def state():
                return js("typeof state === 'undefined' ? null : state")

            def js_wait(expression, timeout=90):
                return wait(lambda: js(expression), timeout)

            def shot(name):
                if shots:
                    web.capture(out, name)

            def click(id):
                js(f"document.getElementById('{id}').click()")

            def edit(text):
                js(f"ui.text.value={json.dumps(text)}; ui.text.dispatchEvent(new Event('input'))")

            def pick_path(button, initial, path):
                click(button)
                picker = wait(
                    lambda: next(
                        (
                            h
                            for h, kind in windows(proc.pid)
                            if h != hwnd and kind == "#32770" and u.GetDlgItem(h, 1)
                        ),
                        None,
                    )
                )

                def filename_field():
                    for h, kind in windows(proc.pid, picker):
                        if kind != "Edit" or not u.IsWindowEnabled(h):
                            continue
                        buf = c.create_unicode_buffer(32768)
                        u.SendMessageW(h, 13, len(buf), c.addressof(buf))
                        if buf.value == initial:
                            return h
                    return None

                field = wait(filename_field, 12)
                set_text(field, str(path))
                u.PostMessageW(picker, 0x111, 1, u.GetDlgItem(picker, 1))

            js_wait("typeof state !== 'undefined' && has(flags.ready)")
            assert js(
                "document.title === '曼波话 Studio' && ui.identity.querySelector('img').naturalWidth > 0"
            )
            click("identity")
            assert js("ui.about.open && ui.about.querySelector('img').naturalWidth > 0")
            metadata = exe.with_name("application.json")
            version = json.loads(metadata.read_bytes())["version"] if metadata.is_file() else None
            if version:
                js_wait(f"ui.version.textContent === {json.dumps(version)}")
            js("ui.about.close()")
            shot("01-idle")
            js(f"ui.port.value={api}")
            click("http")
            js_wait(f"state.port === {api}")
            status, _, response = request(api, "GET", "/health")
            assert status == 200
            if version:
                assert json.loads(response)["version"] == version
            if shots:
                # The separate native process must report a port conflict while Studio owns it.
                other = subprocess.run(
                    [exe.with_name("Manbolize.exe"), "--serve", "--cpu", "--port", str(api)],
                    env=env,
                    cwd=out,
                    timeout=100,
                )
                assert other.returncode == 4
            edit(TEXT)
            shot("02-ready")
            click("generate")
            js_wait("has(flags.generating) && !state.available")
            shot("03-generating")
            overlap = js_wait("has(flags.generating) && state.position > 0 && state")
            assert overlap["available"] > overlap["position"]
            shot("04-streaming")
            click("play")
            paused = js_wait("state.transport === transport.paused && state.position")
            time.sleep(0.2)
            assert state()["position"] == paused
            js("ui.seek.focus(); ui.seek.dispatchEvent(new KeyboardEvent('keydown', {key:'Home'}))")
            js_wait("state.position === 0")
            click("play")
            complete = js_wait("has(flags.complete) && !has(flags.generating) && state")
            assert overlap["first_pcm_us"] <= overlap["first_device_us"] < complete["synthesis_us"]
            studio_process = psutil.Process(proc.pid)
            working_set = studio_process.memory_info().peak_wset
            children = list(studio_process.children(recursive=True))
            webview_rss = 0
            for child in children:
                try:
                    webview_rss += child.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            js_wait("state.transport === transport.ended", 35)
            shot("05-completed")
            target = out / "studio.wav"
            pick_path("export", "朗读.wav", target)
            wait(target.exists)
            audio = measure(target.read_bytes())
            assert abs(audio["seconds"] - complete["available"] / 32000) < 0.002

            left, top, _, _ = win32gui.GetWindowRect(hwnd)
            dpi = u.GetDpiForWindow(hwnd)
            win32gui.MoveWindow(hwnd, left, top, round(612 * dpi / 96), round(570 * dpi / 96), True)
            js_wait("innerWidth < 700")
            edit(TEXT * 5)
            click("generate")
            js_wait("has(flags.generating) && state.position > 0")
            click("cancel")
            js_wait("has(flags.cancelled) && !has(flags.generating)")
            assert state()["take"] == complete["take"]
            shot("06-cancelled-compact")
            edit("好！")
            click("generate")
            short = js_wait(
                f"has(flags.complete) && !has(flags.generating) && state.take !== {complete['take']} && state"
            )
            assert short["take"] != complete["take"]
            shot("07-short-compact")

            click("http")
            js_wait("!state.port && !has(flags.httpBusy)")
            if long:
                manuscript = out / "完整文稿.txt"
                manuscript.write_text(MANUSCRIPT, encoding="utf-8-sig")
                pick_path("open", "", manuscript)
                js_wait("!ui.file.hidden")
                js("ui.auto.checked=false; ui.speed.value='0.75'")
                click("generate")
                js_wait("has(flags.generating) && state.available > 0")
                long_take = js_wait("has(flags.complete) && state.segments === 34 && state", 1200)
                assert long_take["stride"] > 320 and long_take["available"] > 32000 * 90, long_take
                js_wait("peaks.length === 2 * Math.ceil(state.available / state.stride)")
                long_wav = out / "long.wav"
                pick_path("export", "朗读.wav", long_wav)
                wait(long_wav.exists)
                assert (
                    abs(measure(long_wav.read_bytes())["seconds"] - long_take["available"] / 32000)
                    < 0.002
                )
                click("close-file")
                assert js("ui.text.value") == "好！"
                js("ui.auto.checked=true; ui.speed.value='1.00'")
                shot("08-long-compact")
            if shots:
                js("ui.device.value='cpu'; ui.device.dispatchEvent(new Event('change'))")
                js_wait("has(flags.ready) && !has(flags.intel)")
            edit(TEXT * 2)
            click("generate")
            js_wait("has(flags.generating) && state.position > 0")
            started = time.perf_counter()
            u.PostMessageW(hwnd, 0x10, 0, 0)
            assert proc.wait(timeout=25) == 0
            report = {
                "first_playable_s": overlap["first_pcm_us"] / 1e6,
                "first_device_position_s": overlap["first_device_us"] / 1e6,
                "synthesis_s": complete["synthesis_us"] / 1e6,
                "npu_runs": complete["npu_runs"],
                "gpu_runs": complete["gpu_runs"],
                "underruns": complete["underruns"],
                "audio": audio,
                "active_close_s": time.perf_counter() - started,
                "peak_main_working_set_bytes": working_set,
                "sampled_webview_process_rss_bytes": webview_rss,
                "test_webview_data_bytes": sum(
                    f.stat().st_size for f in (out / "webview").rglob("*") if f.is_file()
                ),
            }
            assert report["npu_runs"] and report["gpu_runs"] and not complete["fallback"]
            (out / "studio.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(report, flush=True)
        finally:
            if web:
                web.socket.close()
            if proc.poll() is None:
                proc.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--screenshots", action="store_true")
    parser.add_argument("--long", action="store_true")
    args = parser.parse_args()
    check(args.exe.resolve(), args.output.resolve(), args.screenshots, args.long)
