"""Verify an official NSIS install against the portable ZIP and synthesize on CPU."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile

from tools.packaging.release_package import (
    asset_name,
    check_zip,
    identity,
    installer,
    read_json,
    zip_entries,
)
from tools.packaging.stage import inventory, write_json


def setup(exe, target, *, check=True):
    return subprocess.run(
        f"{subprocess.list2cmdline([str(exe.resolve())])} /S /D={target.resolve()}",
        check=check,
        timeout=300,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).returncode


def uninstall(target):
    uninstaller = target / "Uninstall.exe"
    if not uninstaller.is_file():
        return
    subprocess.run([uninstaller, "/S"], check=True, timeout=60)
    for _ in range(100):
        if not uninstaller.exists():
            return
        time.sleep(0.1)
    raise RuntimeError("Uninstaller did not remove the test installation")


def make_fixture(root, version, compatibility, *, obsolete=False, update=False):
    app, voice = root / "stage", root / "stage/voice"
    voice.mkdir(parents=True)
    (voice / "sample.txt").write_text(version, encoding="utf-8")
    (app / "program.txt").write_text(version, encoding="utf-8")
    if obsolete:
        (app / "obsolete.txt").write_text("Remove on upgrade", encoding="utf-8")
    files = {name: row for name, row in inventory(app).items() if not name.startswith("voice/")}
    meta = dict(
        schema_version=1,
        version=version,
        commit="1" * 40,
        voice_compatibility_id=compatibility,
        files=files,
    )
    write_json(app / "application.json", meta)
    write_json(
        voice / "release.json",
        dict(identity(version, "1" * 40, compatibility), files=inventory(voice)),
    )
    full = inventory(app)
    write_json(app / "files.json", full)
    owned = [*full, "files.json"]
    assets = root / "assets"
    assets.mkdir()
    installer(app, assets / "fixture-setup.exe", owned, version)
    if update:
        payload = root / "application"
        payload.mkdir()
        for name in [*meta["files"], "application.json"]:
            shutil.copy2(app / name, payload / name)
        installer(payload, assets / "update.exe", owned, version, update=True)
    return assets


def check_updates(root):
    version, newer, different = "v2024-01-01-00", "v2024-01-01-03", "v2024-01-01-04"
    compatible = hashlib.sha256(b"same voice interval").hexdigest()
    changed = hashlib.sha256(b"new voice interval").hexdigest()
    first = make_fixture(root / "first", version, compatible, obsolete=True)
    next_release = make_fixture(root / "next", newer, compatible, update=True)
    next_voice = make_fixture(root / "new-voice", different, changed, update=True)
    target = root / "update 安装"
    setup(first / "fixture-setup.exe", target)
    try:
        voice = inventory(target / "voice")
        setting = target / "user.json"
        setting.write_text("user preferences", encoding="utf-8")
        app = read_json(target / "application.json")
        assert setup(next_voice / "update.exe", target, check=False) == 2
        assert read_json(target / "application.json") == app
        assert inventory(target / "voice") == voice
        assert setup(next_release / "update.exe", root / "unidentified", check=False) == 2
        sample = target / "voice/sample.txt"
        sample.unlink()
        assert setup(next_release / "update.exe", target, check=False) == 2
        assert read_json(target / "application.json") == app
        sample.write_text(version, encoding="utf-8")
        obsolete = target / "obsolete.txt"
        with obsolete.open("rb"):
            assert setup(next_release / "update.exe", target, check=False) == 2
        assert read_json(target / "application.json") == app
        setup(next_release / "update.exe", target)
        assert read_json(target / "application.json")["version"] == newer
        assert not obsolete.exists()
        assert inventory(target / "voice") == voice
        setup(next_voice / "fixture-setup.exe", target)
        assert read_json(target / "voice/release.json")["version"] == different
        assert setting.read_text(encoding="utf-8") == "user preferences"
    finally:
        uninstall(target)
    assert setting.read_text(encoding="utf-8") == "user preferences"
    portable = root / "portable"
    shutil.copytree(first.parent / "stage", portable)
    setup(next_release / "update.exe", portable)
    assert read_json(portable / "application.json")["version"] == newer
    assert inventory(portable / "voice") == voice
    assert not (portable / "Uninstall.exe").exists()
    print(
        "PASS compatible update, safe refusal, rollback, obsolete files, settings and complete upgrade"
    )


def check(assets, version, output):
    import winreg

    from tests.integration.run_candidate import server

    key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Manbolize-Mambo"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
            raise ValueError("Use a test account without an existing Mambo uninstall registration")
    except FileNotFoundError:
        pass
    output.mkdir(parents=True, exist_ok=False)
    target = output / "Manbolize 安装"
    setup(assets / asset_name(version, "setup.exe"), target)
    try:
        installed = inventory(target)
        installed.pop("Uninstall.exe")
        profile = read_json(target / "files.json")
        installed.pop("files.json")
        assert installed == profile
        assert read_json(target / "application.json")["version"] == version
        portable = assets / asset_name(version, "portable.zip")
        with zipfile.ZipFile(portable) as archive:
            entries = zip_entries(archive, "Manbolize/")
            with archive.open(entries.pop("files.json")) as stream:
                assert json.load(stream) == profile
            check_zip(archive, entries, profile)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "tests.integration.run_candidate",
                target,
                output / "cpu",
                "--mode",
                "cpu",
            ],
            check=True,
        )
        live = output / "live"
        live.mkdir()
        update = assets / asset_name(version, "update.exe")
        with server(target, live, "cpu"):
            assert setup(update, target, check=False) == 2
            assert read_json(target / "files.json") == profile
            assert not (target / ".manbolize-transaction").exists()
        print("PASS update refuses a running native process without changing files")
    finally:
        uninstall(target)
    check_updates(output / "fixtures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("version")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    check(args.assets, args.version, args.output)
