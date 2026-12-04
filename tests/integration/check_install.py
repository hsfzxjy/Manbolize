"""Exercise the shipped installer, installed Win32 app and per-file uninstaller."""

import argparse
import hashlib
import json
import os
import socket
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from tests.integration.check_gui import main as check_gui
from tests.integration.check_http import ROOT


def digest(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def check(setup, archive):
    evidence = ROOT / "artifacts"
    trial = Path(tempfile.mkdtemp(prefix="安装 验证 ", dir=evidence))
    target = trial / "本地 语音"
    scratch = trial / "temp"
    scratch.mkdir()
    env = dict(os.environ, TEMP=str(scratch), TMP=str(scratch))
    # NSIS parses the rest of the raw command line following an unquoted final /D=.
    install = f"{subprocess.list2cmdline([str(setup)])} /S /D={target}"
    subprocess.run(install, env=env, check=True, timeout=300)
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            relative = Path(*Path(entry.filename).parts[1:])
            with z.open(entry) as src, (target / relative).open("rb") as dst:
                assert digest(src) == digest(dst), relative
        count = len(z.infolist())
    report = {
        "matched_files": count,
        "installed_bytes": sum(f.stat().st_size for f in target.rglob("*") if f.is_file()),
    }
    user_file = target / "我的录音.wav"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    check_gui(target / "EasyManbo.exe", user_file, port, True)
    if (target / "EasyManboStudio.exe").is_file():
        from tests.integration.check_studio import check as check_studio

        check_studio(target / "EasyManboStudio.exe", trial / "studio")
        report["studio"] = "PASS"
    with user_file.open("rb") as stream:
        expected = digest(stream)
    refused = subprocess.run(install, env=env, timeout=60)
    assert refused.returncode != 0, "nonempty install must be refused"
    subprocess.run([target / "Uninstall.exe", "/S"], env=env, check=True, timeout=60)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and list(target.iterdir()) != [user_file]:
        time.sleep(0.2)
    assert list(target.iterdir()) == [user_file], list(target.iterdir())
    with user_file.open("rb") as stream:
        assert digest(stream) == expected
    report.update(reinstall_exit=refused.returncode, preserved_wav_sha256=expected)
    (trial / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(trial, report, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("setup", type=Path)
    p.add_argument("archive", type=Path)
    a = p.parse_args()
    check(a.setup.resolve(), a.archive.resolve())
