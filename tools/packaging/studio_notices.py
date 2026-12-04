"""Collect Windows Studio dependency notices from the locked Cargo graph."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIO = ROOT / "studio"


def write_notice(destination):
    cargo = json.loads(
        subprocess.check_output(
            [
                "cargo",
                "metadata",
                "--locked",
                "--format-version",
                "1",
                "--filter-platform",
                "x86_64-pc-windows-msvc",
                "--manifest-path",
                STUDIO / "Cargo.toml",
            ]
        )
    )
    grouped = {}
    index = []
    for crate in sorted(cargo["packages"], key=lambda crate: (crate["name"], crate["version"])):
        if not crate["source"]:
            continue
        label = f"{crate['name']} {crate['version']}"
        root = Path(crate["manifest_path"]).parent
        declared = root / crate["license_file"] if crate["license_file"] else None
        files = [
            f
            for f in sorted(root.iterdir())
            if f.is_file()
            and f.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))
        ]
        if declared and declared.is_file() and declared not in files:
            files.append(declared)
        if not files:
            name = "webview2-com" if crate["name"] == "webview2-com-sys" else crate["name"]
            files = [STUDIO / "licenses" / f"{name}.txt"]
        index.append(
            f"{label} | {crate['license'] or 'See license text'} | {crate['repository'] or crate['source']}"
        )
        for file in files:
            content = file.read_text(encoding="utf-8", errors="strict").strip()
            grouped.setdefault(content, []).append(label)
    parts = [
        "Manbolize Studio — third-party notices",
        "Locked Windows x64 Cargo dependency graph",
        *index,
    ]
    for content, labels in grouped.items():
        parts.extend(["", "=" * 70, ", ".join(dict.fromkeys(labels)), "", content])
    editor = (STUDIO / "licenses/editor-notices.txt").read_text(encoding="utf-8").strip()
    parts.extend(["", "=" * 70, editor])
    destination.write_text("\n".join(parts) + "\n", encoding="utf-8")
