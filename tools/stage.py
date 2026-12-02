"""Assemble a self-contained offline portable directory. Run from the repository."""

import argparse
import hashlib
import importlib.metadata
import json
import shutil
from pathlib import Path

import openvino

ROOT = Path(__file__).resolve().parents[1]
DLLS = [
    "openvino.dll",
    "openvino_onnx_frontend.dll",
    "tbb12.dll",
    "openvino_intel_gpu_plugin.dll",
    "openvino_intel_npu_plugin.dll",
    "openvino_intel_npu_compiler_loader.dll",
    "openvino_intel_npu_compiler.dll",
    "openvino_intel_npu_vm_runtime.dll",
]


def stage(dest, voice):
    dest.mkdir(parents=True, exist_ok=False)
    notices = dest / "licenses"
    notices.mkdir()
    shutil.copytree(voice, dest / "voice")
    shutil.copy2(ROOT / "build/Release/EasyManbo.exe", dest)
    shutil.copy2(ROOT / ".cache/ort/runtimes/win-x64/native/onnxruntime.dll", dest)
    libs = Path(openvino.__file__).parent / "libs"
    for dll in DLLS:
        shutil.copy2(libs / dll, dest)
    # Redistributable app-local CRT from Visual Studio, for machines without developer tools.
    crt = Path(
        "C:/Program Files (x86)/Microsoft Visual Studio/2022/BuildTools/VC/Redist/MSVC/14.44.35112/x64/Microsoft.VC143.CRT"
    )
    for name in [
        "msvcp140.dll",
        "msvcp140_1.dll",
        "msvcp140_2.dll",
        "msvcp140_atomic_wait.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "concrt140.dll",
    ]:
        shutil.copy2(crt / name, dest)
    for path, name in [
        (".cache/genie/LICENSE", "genie-MIT.txt"),
        (".cache/genie/NOTICE", "genie-NOTICE.txt"),
        (".cache/ort/LICENSE", "onnxruntime-LICENSE.txt"),
        (".cache/ort/ThirdPartyNotices.txt", "onnxruntime-notices.txt"),
        (".cache/http/LICENSE", "httplib-MIT.txt"),
        (".cache/converter/LICENSE", "Genie-TTS-MIT.txt"),
        (".cache/genie/third_party/g2pm/LICENSE", "g2pm-Apache.txt"),
        (".cache/genie/third_party/jieba/LICENSE", "jieba-MIT.txt"),
    ]:
        shutil.copy2(ROOT / path, notices / name)
    ov = importlib.metadata.distribution("openvino")
    for file in ov.files:
        if ".dist-info/licenses/" in str(file):
            shutil.copy2(ov.locate_file(file), notices / ("openvino-" + file.name))
    for source in (ROOT / "docs/notices").glob("*"):
        shutil.copy2(source, notices)
    rows = {}
    for f in sorted(dest.rglob("*")):
        if f.is_file():
            with f.open("rb") as stream:
                rows[f.relative_to(dest).as_posix()] = [
                    f.stat().st_size,
                    hashlib.file_digest(stream, "sha256").hexdigest(),
                ]
    (dest / "files.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(dest, sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="EasyManbo")
    p.add_argument("--voice", type=Path, default=ROOT / "artifacts/formant")
    args = p.parse_args()
    if Path(args.name).name != args.name or args.name in (".", ".."):
        p.error("Specify a new directory name under dist/")
    stage(ROOT / "dist" / args.name, args.voice)
