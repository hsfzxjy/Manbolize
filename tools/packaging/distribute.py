"""Package the staged, tested files and generate an explicit uninstall file list."""

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def package(stage, zip_only):
    files = sorted(f for f in stage.rglob("*") if f.is_file())
    records = json.loads((stage / "files.json").read_text(encoding="utf-8"))
    for f in files:
        name = f.relative_to(stage).as_posix()
        if name == "files.json":
            continue
        with f.open("rb") as stream:
            assert records[name] == [
                f.stat().st_size,
                hashlib.file_digest(stream, "sha256").hexdigest(),
            ], f
    assert set(records) == {p.relative_to(stage).as_posix() for p in files} - {"files.json"}
    archive = stage.with_suffix(".zip")
    tmp = archive.with_suffix(".zip.part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for f in files:
            z.write(f, Path(stage.name) / f.relative_to(stage))
    tmp.replace(archive)
    print(archive.name, archive.stat().st_size, flush=True)
    if not zip_only:
        # Paths originate only from the staged first-party package.
        dest = ROOT / "build/uninstall-files.nsh"
        dirs = sorted(
            {q for f in files for q in f.relative_to(stage).parents if q != Path(".")},
            key=lambda d: (-len(d.parts), str(d)),
        )
        dest.write_text(
            "\n".join(
                [f'Delete "$INSTDIR\\{f.relative_to(stage)}"' for f in files]
                + [f'RMDir "$INSTDIR\\{q}"' for q in dirs]
            ),
            encoding="utf-8-sig",
        )
        voice = json.loads((stage / "voice/manifest.json").read_text(encoding="utf-8"))["name"]
        setup = stage.parent / (stage.name + "-Setup.exe")
        subprocess.run(
            [
                ROOT / ".cache/nsis-3.13/makensis.exe",
                "/V2",
                "/INPUTCHARSET",
                "UTF8",
                *(["/DMAMBO"] if voice == "mambo" else []),
                *(["/DSTUDIO"] if (stage / "EasyManboStudio.exe").is_file() else []),
                f"/DPACKAGE={stage}",
                f"/DOWNED={dest}",
                f"/DOUTPUT={setup}",
                ROOT / "packaging/setup.nsi",
            ],
            check=True,
        )
        print(setup.name, setup.stat().st_size, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", type=Path)
    p.add_argument("--zip-only", action="store_true")
    a = p.parse_args()
    package(a.stage.resolve(), a.zip_only)
