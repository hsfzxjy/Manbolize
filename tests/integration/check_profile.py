"""Open an external data-only pack through the real Windows dialog, then synthesize by HTTP."""

import argparse
import ctypes as c
import json
import os
from pathlib import Path
import subprocess
import tempfile

from tests.integration.check_gui import u, wait, windows, set_text
from tests.integration.check_http import request, measure, ROOT


def test(exe, index):
    env = dict(os.environ, PATH=os.path.join(os.environ["WINDIR"], "System32"))
    startup = subprocess.STARTUPINFO()
    startup.dwFlags = subprocess.STARTF_USESHOWWINDOW
    proc = subprocess.Popen([exe, "--cpu"], env=env, startupinfo=startup)
    try:

        def main_dialog():
            return next(
                (h for h, k in windows(proc.pid) if k == "#32770" and u.GetDlgItem(h, 1010)), None
            )

        dialog = wait(main_dialog)
        wait(lambda: u.IsWindowEnabled(u.GetDlgItem(dialog, 1010)))
        draft = "重庆的银行今天几点开门？"
        editor = u.GetDlgItem(dialog, 1001)
        u.SendMessageW(editor, 0xB1, 0, -1)  # Select current text.
        buffer = c.create_unicode_buffer(draft)
        u.SendMessageW(
            editor, 0xC2, 1, c.addressof(buffer)
        )  # Replace as an edit, emitting EN_CHANGE.
        rate = u.GetDlgItem(dialog, 1012)
        assert u.SendMessageW(rate, 0x14E, 3, 0) == 3
        u.SendMessageW(dialog, 0x111, 1012 | (1 << 16), rate)
        u.PostMessageW(u.GetDlgItem(dialog, 1010), 0xF5, 0, 0)
        picker = wait(
            lambda: next(
                (
                    h
                    for h, k in windows(proc.pid)
                    if k == "#32770" and h != dialog and u.GetDlgItem(h, 1)
                ),
                None,
            )
        )

        def read(handle):
            buf = c.create_unicode_buffer(2048)
            u.SendMessageW(handle, 13, len(buf), c.addressof(buf))
            return buf.value

        field = wait(
            lambda: next(
                (
                    h
                    for h, k in windows(proc.pid, picker)
                    if k == "Edit" and read(h) == "files.json"
                ),
                None,
            )
        )
        set_text(field, str(index))
        assert read(field) == str(index)
        print("Opening", read(field), "in dialog", hex(picker), "owner", hex(dialog), flush=True)
        u.PostMessageW(u.GetDlgItem(picker, 1), 0xF5, 0, 0)

        def loading_dialog():
            h = main_dialog()
            if h and (h != dialog or not u.IsWindowEnabled(u.GetDlgItem(h, 1002))):
                return h
            return None

        new = wait(loading_dialog)
        wait(lambda: u.IsWindowEnabled(u.GetDlgItem(new, 1002)))
        value = c.create_unicode_buffer(120)
        u.SendMessageW(u.GetDlgItem(new, 1001), 13, 120, c.addressof(value))
        assert value.value == draft
        assert u.SendMessageW(u.GetDlgItem(new, 1012), 0x147, 0, 0) == 3
        assert read(u.GetDlgItem(new, 1013)) == f"{len(draft)} 字符"
        set_text(u.GetDlgItem(new, 1008), "19886")
        u.PostMessageW(u.GetDlgItem(new, 1007), 0xF5, 0, 0)
        wait(lambda: not u.IsWindowEnabled(u.GetDlgItem(new, 1008)))
        assert not u.IsWindowEnabled(u.GetDlgItem(new, 1010))

        def available():
            try:
                return request(19886, "GET", "/health")[0] == 200
            except OSError:
                return False

        wait(available)
        # Exercise the same documented PowerShell call used by a Windows client.
        output = Path(tempfile.mkdtemp(prefix="profile-check-", dir=ROOT / "artifacts")) / "api.wav"
        voice = json.loads((index.parent / "voice/manifest.json").read_bytes())["name"]
        script = """$ErrorActionPreference='Stop'
$body=@{model='gpt-sovits';voice=$env:PROFILE_TEST_VOICE;input='重庆的银行今天几点开门？';speed=1.1} | ConvertTo-Json
Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:19886/v1/audio/speech' -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -OutFile $env:PROFILE_TEST_WAV"""
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            env=dict(os.environ, PROFILE_TEST_WAV=str(output), PROFILE_TEST_VOICE=voice),
            check=True,
            timeout=120,
        )
        assert json.loads(request(19886, "GET", "/v1/voices")[2])["voices"][0]["id"] == voice
        print(
            "PASS same-process profile switch, preserved draft, PowerShell WAV",
            measure(output.read_bytes()),
            flush=True,
        )
        u.PostMessageW(new, 0x10, 0, 0)
        assert proc.wait(timeout=25) == 0
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=25)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("exe", type=Path)
    p.add_argument("index", type=Path)
    a = p.parse_args()
    test(a.exe.resolve(), a.index.resolve())
