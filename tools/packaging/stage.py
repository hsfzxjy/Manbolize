"""Assemble a self-contained offline portable directory. Run from the repository."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
from pathlib import Path

from tools.packaging.studio_notices import write_notice

ROOT = Path(__file__).resolve().parents[2]
DLLS = [
    "openvino.dll",
    "openvino_onnx_frontend.dll",
    "tbb12.dll",
    "openvino_intel_gpu_plugin.dll",
    "openvino_intel_npu_plugin.dll",
]
NATIVE = ROOT / "build/Release"
STUDIO = ROOT / "studio/target/release/ManbolizeStudio.exe"


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    return {
        f.relative_to(root).as_posix(): [f.stat().st_size, digest(f)]
        for f in sorted(root.rglob("*"))
        if f.is_file()
    }


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find_crt():
    vswhere = (
        Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    )
    installations = subprocess.check_output(
        [vswhere, "-products", "*", "-version", "[17.0,18.0)", "-property", "installationPath"],
        text=True,
    ).splitlines()
    for root in installations:
        choices = sorted(Path(root).glob("VC/Redist/MSVC/14.44.*/x64/Microsoft.VC143.CRT"))
        if choices:
            return choices[-1]
    raise FileNotFoundError("Install the Visual Studio 2022 v143 (14.44) x64 redistributable tools")


def complete_voice(voice, encoder=None):
    manifest = voice / "manifest.json"
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    for role, file in [
        ("english_cmu_dict", "cmudict.bin"),
        ("english_pos_tagger", "pos_tagger.bin"),
        ("english_g2p_model", "english_g2p.bin"),
    ]:
        target = voice / "models" / file
        shutil.copy2(ROOT / ".cache/genie/third_party/english" / file, target)
        spec["models"].append(
            dict(
                role=role,
                file="models/" + file,
                sha256=digest(target),
            )
        )
    if encoder:
        target = voice / "models/roberta.onnx"
        shutil.copy2(encoder, target)
        with target.open("rb") as stream:
            next(x for x in spec["models"] if x["role"] == "roberta")["sha256"] = (
                hashlib.file_digest(stream, "sha256").hexdigest()
            )
    write_json(manifest, spec)


def stage(
    dest, voice, encoder=None, native_only=False, *, native=NATIVE, studio=STUDIO, sealed=False
):
    import openvino

    dest.mkdir(parents=True, exist_ok=False)
    notices = dest / "licenses"
    notices.mkdir()
    shutil.copytree(voice, dest / "voice")
    if not sealed:
        complete_voice(dest / "voice", encoder)
    spec = json.loads((voice / "manifest.json").read_text(encoding="utf-8"))
    for name in ("Manbolize.exe", "ManbolizeCore.dll"):
        shutil.copy2(native / name, dest)
    if not native_only:
        shutil.copy2(studio, dest)
        write_notice(notices / "Studio-dependencies.txt")
    shutil.copy2(ROOT / ".cache/ort/runtimes/win-x64/native/onnxruntime.dll", dest)
    libs = Path(openvino.__file__).parent / "libs"
    for dll in DLLS:
        shutil.copy2(libs / dll, dest)
    # Redistributable app-local CRT from Visual Studio, for machines without developer tools.
    crt = find_crt()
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
        ("LICENSE", "Manbolize-LICENSE.txt"),
        (".cache/genie/third_party/english/LICENSE", "English-G2P-LICENSE.txt"),
        (".cache/reference/LICENSE", "GPT-SoVITS-MIT.txt"),
        (".cache/genie/LICENSE", "genie-MIT.txt"),
        (".cache/genie/NOTICE", "genie-NOTICE.txt"),
        (".cache/ort/LICENSE", "onnxruntime-LICENSE.txt"),
        (".cache/ort/ThirdPartyNotices.txt", "onnxruntime-notices.txt"),
        (".cache/http/LICENSE", "httplib-MIT.txt"),
        (".cache/sonic/LICENSE", "Sonic-Apache.txt"),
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
    if spec["name"] == "mambo":
        for relative in [
            "README.md",
            "README.en.md",
            "docs/HTTP.md",
            "docs/studio.png",
            "docs/window.png",
            "docs/voices/mambo.txt",
            "studio/ui/manbolize.svg",
        ]:
            target = dest / relative
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(ROOT / relative, target)
    write_json(dest / "files.json", inventory(dest))
    print(dest, sum(p.stat().st_size for p in dest.rglob("*") if p.is_file()))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="Manbolize")
    p.add_argument("--voice", type=Path, default=ROOT / "artifacts/mambo-reference-voice")
    p.add_argument("--encoder", type=Path, help="Experimental replacement RoBERTa ONNX")
    p.add_argument("--native-only", action="store_true", help="Stage a development fixture")
    p.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    args = p.parse_args()
    if Path(args.name).name != args.name or args.name in (".", ".."):
        p.error("--name must be a single directory name within --output-dir")
    stage(args.output_dir / args.name, args.voice, args.encoder, args.native_only)
