"""Verify an official NSIS install against the portable ZIP and synthesize on CPU."""

import argparse
from pathlib import Path
import subprocess
import sys
import time
import zipfile

from tools.packaging.release_package import asset_name, check_zip, read_json, zip_entries
from tools.packaging.stage import inventory


def setup(exe, target, *, check=True):
    return subprocess.run(
        f"{subprocess.list2cmdline([str(exe.resolve())])} /S /D={target.resolve()}",
        check=check,
        timeout=300,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).returncode


def check(assets, version, output):
    import winreg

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
        uninstaller = target / "Uninstall.exe"
        installed.pop("Uninstall.exe")
        profile = read_json(target / "files.json")
        installed.pop("files.json")
        assert installed == profile
        assert read_json(target / "application.json")["version"] == version
        portable = assets / asset_name(version, "portable.zip")
        with zipfile.ZipFile(portable) as archive:
            entries = zip_entries(archive, "Manbolize/")
            with archive.open(entries.pop("files.json")) as stream:
                import json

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
    finally:
        if (target / "Uninstall.exe").is_file():
            subprocess.run([target / "Uninstall.exe", "/S"], check=True, timeout=60)
            for _ in range(100):
                if not uninstaller.exists():
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("Uninstaller did not remove the test installation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path)
    parser.add_argument("version")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    check(args.assets, args.version, args.output)
