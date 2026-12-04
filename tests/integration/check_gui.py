"""Exercise the real Win32 dialog, cancel, export and GUI/API contention on Windows."""

import argparse
import json
import ctypes as c
from ctypes import wintypes as w
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tests.integration.check_http import ROOT, TEXTS, measure, payload, request

u = c.WinDLL("user32", use_last_error=True)
CB = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
u.GetDlgItem.argtypes = [w.HWND, c.c_int]
u.GetDlgItem.restype = w.HWND
u.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
u.SendMessageW.restype = w.LPARAM
u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
u.IsWindowEnabled.argtypes = [w.HWND]
u.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
u.EnumWindows.argtypes = [CB, w.LPARAM]
u.EnumChildWindows.argtypes = [w.HWND, CB, w.LPARAM]
u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, c.c_int]


def wait(fn, timeout=90):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        v = fn()
        if v:
            return v
        time.sleep(0.08)
    raise TimeoutError(fn)


def windows(pid, parent=None):
    result = []

    @CB
    def collect(h, _):
        owner = w.DWORD()
        u.GetWindowThreadProcessId(h, c.byref(owner))
        if owner.value == pid:
            label = c.create_unicode_buffer(128)
            u.GetClassNameW(h, label, 128)
            result.append((h, label.value))
        return True

    if parent:
        u.EnumChildWindows(parent, collect, 0)
    else:
        u.EnumWindows(collect, 0)
    return result


def set_text(handle, text):
    data = c.create_unicode_buffer(text)
    assert u.SendMessageW(handle, 12, 0, c.addressof(data))


def main(exe, out, port, intel, manuscript=None, paste=None):
    assert not out.exists(), f"Output already exists: {out}"
    startup = subprocess.STARTUPINFO()
    startup.dwFlags = subprocess.STARTF_USESHOWWINDOW
    env = dict(os.environ, PATH=os.path.join(os.environ["WINDIR"], "System32"))
    with subprocess.Popen(
        [exe] + (["--intel"] if intel else ["--cpu"]), startupinfo=startup, env=env
    ) as proc:
        try:
            dialog = wait(
                lambda: next(
                    (h for h, k in windows(proc.pid) if k == "#32770" and u.GetDlgItem(h, 1001)),
                    None,
                )
            )

            def item(n):
                return u.GetDlgItem(dialog, n)

            def click(n):
                u.PostMessageW(item(n), 0xF5, 0, 0)

            def enabled(n):
                return u.IsWindowEnabled(item(n))

            def label(n):
                buf = c.create_unicode_buffer(120)
                u.SendMessageW(item(n), 13, len(buf), c.addressof(buf))
                return buf.value

            def edit(text):
                data = c.create_unicode_buffer(text)
                u.SendMessageW(item(1001), 0xB1, 0, -1)  # EM_SETSEL
                u.SendMessageW(item(1001), 0xC2, 1, c.addressof(data))  # EM_REPLACESEL

            wait(lambda: enabled(1002))
            set_text(item(1008), str(port))
            click(1007)
            wait(lambda: not enabled(1008))

            def api_ready():
                try:
                    return request(port, "GET", "/health")[0] == 200
                except OSError:
                    return False

            wait(api_ready)
            voice = json.loads((exe.parent / "voice/manifest.json").read_text(encoding="utf-8"))[
                "name"
            ]
            assert json.loads(request(port, "GET", "/v1/voices")[2])["voices"][0]["id"] == voice
            # Keep a real long request running, observe API contention and cancel from the GUI.
            draft = TEXTS[2] * 100
            edit(draft)
            assert label(1013) == f"{len(draft)} 字符"
            click(1002)
            wait(lambda: enabled(1003))
            assert request(port, "POST", "/v1/audio/speech", payload(TEXTS[0], voice))[0] == 429
            streaming = bool(item(1022))
            if streaming:
                wait(lambda: "已生成 1 段" in label(1006) and "0.0 / 0.0" not in label(1006))
                wait(lambda: "暂停" in label(1004) and enabled(1003))
                click(1004)
                wait(lambda: "继续" in label(1004))
                click(1004)
                wait(lambda: "暂停" in label(1004))
            click(1003)
            wait(lambda: enabled(1002))
            entered = (
                paste.read_text(encoding="utf-8-sig").replace("\n", "\r\n") if paste else TEXTS[0]
            )
            edit(entered)
            if manuscript:
                click(1014)
                picker = wait(
                    lambda: next(
                        (
                            h
                            for h, k in windows(proc.pid)
                            if h != dialog and k == "#32770" and u.GetDlgItem(h, 1)
                        ),
                        None,
                    )
                )

                def field_text(h):
                    buf = c.create_unicode_buffer(32768)
                    u.SendMessageW(h, 13, len(buf), c.addressof(buf))
                    return buf.value

                field = wait(
                    lambda: next(
                        (
                            h
                            for h, k in windows(proc.pid, picker)
                            if k == "Edit" and field_text(h) == "*.txt"
                        ),
                        None,
                    )
                )
                set_text(field, str(manuscript.resolve()))
                assert field_text(field) == str(manuscript.resolve())
                u.PostMessageW(u.GetDlgItem(picker, 1), 0xF5, 0, 0)
                wait(lambda: "返回编辑" in label(1014))
                assert label(1013) == manuscript.name
            else:
                assert label(1013) == f"{len(entered)} 字符"
            assert u.SendMessageW(item(1012), 0x147, 0, 0) == 2  # CB_GETCURSEL
            assert u.SendMessageW(item(1012), 0x14E, 4, 0) == 4  # CB_SETCURSEL
            u.SendMessageW(dialog, 0x111, 1012 | (1 << 16), item(1012))  # CBN_SELCHANGE
            click(1002)
            wait(lambda: enabled(1005), 3600 if manuscript or paste else 90)
            assert "秒" in label(1006) and "1.25" in label(1006)
            if manuscript:
                click(1014)
                wait(lambda: enabled(1001))
                assert label(1001) == TEXTS[0]
            click(1005)
            save = wait(
                lambda: next(
                    (
                        h
                        for h, k in windows(proc.pid)
                        if h != dialog and k == "#32770" and u.GetDlgItem(h, 1)
                    ),
                    None,
                )
            )
            fields = wait(
                lambda: [
                    h for h, k in windows(proc.pid, save) if k == "Edit" and u.IsWindowEnabled(h)
                ]
            )
            assert fields, windows(proc.pid, save)
            set_text(fields[-1], str(out.resolve()))
            u.PostMessageW(save, 0x111, 1, u.GetDlgItem(save, 1))
            wait(lambda: out.is_file() and out.stat().st_size > 44)
            print("GUI export", measure(out.read_bytes()), flush=True)
            if streaming:
                click(1022)
                wait(lambda: "播放" in label(1004))
            click(1004)
            outcome = wait(
                lambda: "playing"
                if ("暂停" if streaming else "停止") in label(1004)
                else ("no-device" if "无法播放" in label(1006) else None)
            )
            if outcome == "playing":
                click(1022 if streaming else 1004)
                wait(lambda: "暂停" not in label(1004) and "停止" not in label(1004))
            print("Playback device:", outcome, flush=True)
            with ThreadPoolExecutor(1) as pool:
                future = pool.submit(
                    request, port, "POST", "/v1/audio/speech", payload(TEXTS[1], voice)
                )
                assert future.result()[0] == 200
            print(
                "PASS GUI cancellation, shared engine, WAV export, playback command, concurrent API",
                flush=True,
            )
            u.PostMessageW(dialog, 0x10, 0, 0)
            assert proc.wait(timeout=20) == 0
        finally:
            if proc.poll() is None:
                proc.terminate()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("exe", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / "artifacts/gui.wav")
    p.add_argument("--port", type=int, default=19881)
    p.add_argument("--intel", action="store_true")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--manuscript", type=Path)
    source.add_argument(
        "--paste", type=Path, help="Paste a complete UTF-8 manuscript into the editor"
    )
    a = p.parse_args()
    main(a.exe.resolve(), a.out, a.port, a.intel, a.manuscript, a.paste)
