"""Export just the data and notices of a verified, staged local v2 voice."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil


def export(package, dest):
    manifest = json.loads((package / "voice/manifest.json").read_text(encoding="utf-8"))
    if manifest["model_version"] != "v2" or manifest["name"] not in {"formant", "mambo"}:
        raise ValueError("Select a supported fixed v2 profile")
    if manifest["name"] == "mambo" and not (package / "voice/RIGHTS.txt").is_file():
        raise ValueError(
            "Include the reviewed checkpoint and reference permissions in voice/RIGHTS.txt"
        )
    files = json.loads((package / "files.json").read_text(encoding="utf-8"))
    folder = dest.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    records = {}
    for name, entry in files.items():
        if not name.startswith(("voice/", "licenses/")):
            continue
        src = (package / name).resolve()
        if not src.is_relative_to(package.resolve()):
            raise ValueError(name)
        with src.open("rb") as handle:
            if [src.stat().st_size, hashlib.file_digest(handle, "sha256").hexdigest()] != entry:
                raise ValueError(f"Staged file failed verification: {name}")
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        records[name] = entry
    (folder / "files.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    print("Exported", len(records), "files", folder, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("package", type=Path)
    p.add_argument("destination", type=Path)
    a = p.parse_args()
    export(a.package, a.destination)
