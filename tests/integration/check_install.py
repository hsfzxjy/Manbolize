"""Exercise the shipped installer, installed Win32 app and per-file uninstaller."""

import argparse
import hashlib
import json
import os
import socket
import subprocess
import tempfile
import time
import winreg
import zipfile
from pathlib import Path

import win32api
from win32com.client import Dispatch

from tests.integration.check_gui import main as check_gui
from tests.integration.check_http import ROOT


def digest(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def shell_entries(edition):
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\Manbolize-{edition}"
    group = "Manbolize" if edition == "Mambo" else "Manbolize Preview"
    shell = Dispatch("WScript.Shell")
    shortcuts = Path(shell.SpecialFolders("Programs")) / group
    return key, shortcuts, shell


def check_entries(target, key, shortcuts, shell):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as entry:
        assert winreg.QueryValueEx(entry, "DisplayName")[0].startswith("Manbolize（曼波话")
        assert Path(winreg.QueryValueEx(entry, "InstallLocation")[0]) == target
        assert winreg.QueryValueEx(entry, "UninstallString")[0] == f'"{target / "Uninstall.exe"}"'
        assert winreg.QueryValueEx(entry, "DisplayIcon")[0] == f"{target / 'Manbolize.exe'},0"
    for name, link_name in [
        ("Manbolize.exe", "Manbolize.lnk"),
        ("ManbolizeStudio.exe", "Manbolize Studio.lnk"),
    ]:
        exe = target / name
        link = shortcuts / link_name
        assert link.is_file() == exe.is_file(), link
        if exe.is_file():
            shortcut = shell.CreateShortcut(str(link))
            assert Path(shortcut.TargetPath) == exe
            icon, index = shortcut.IconLocation.rsplit(",", 1)
            assert Path(icon) == exe and int(index) == 0, shortcut.IconLocation


def has_uninstall_entry(key):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
            return True
    except FileNotFoundError:
        return False


def embedded_icons(exe):
    load_as_datafile, rt_icon = 2, 3
    resource = win32api.LoadLibraryEx(str(exe), 0, load_as_datafile)
    try:
        return {
            win32api.LoadResource(resource, rt_icon, name)
            for name in win32api.EnumResourceNames(resource, rt_icon)
        }
    finally:
        win32api.FreeLibrary(resource)


def check(setup, archive):
    with zipfile.ZipFile(archive) as z:
        manifest = z.read(archive.stem + "/voice/manifest.json")
    edition = "Mambo" if json.loads(manifest)["name"] == "mambo" else "Preview"
    key, shortcuts, shell = shell_entries(edition)
    assert not has_uninstall_entry(key) and not shortcuts.exists(), (
        f"Use a test account without existing Manbolize {edition} shell entries"
    )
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
    check_entries(target, key, shortcuts, shell)
    assert embedded_icons(setup) == embedded_icons(target / "Uninstall.exe")
    user_file = target / "我的录音.wav"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    check_gui(target / "Manbolize.exe", user_file, port, True)
    if (target / "ManbolizeStudio.exe").is_file():
        from tests.integration.check_workspaces import check as check_studio

        check_studio(target / "ManbolizeStudio.exe", trial / "studio")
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
    assert not shortcuts.exists(), shortcuts
    assert not has_uninstall_entry(key), key
    with user_file.open("rb") as stream:
        assert digest(stream) == expected
    report.update(
        reinstall_exit=refused.returncode,
        preserved_wav_sha256=expected,
        shell_entries="PASS",
        uninstaller_icons="PASS",
    )
    (trial / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(trial, report, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("setup", type=Path)
    p.add_argument("archive", type=Path)
    a = p.parse_args()
    check(a.setup.resolve(), a.archive.resolve())
