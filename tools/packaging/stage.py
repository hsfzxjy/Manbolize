"""Assemble a self-contained offline portable directory. Run from the repository."""

import argparse
import hashlib
import importlib.metadata
import json
import shutil
from pathlib import Path

import openvino

from tools.packaging.studio_notices import write_notice

ROOT = Path(__file__).resolve().parents[2]
DLLS = [
    "openvino.dll",
    "openvino_onnx_frontend.dll",
    "tbb12.dll",
    "openvino_intel_gpu_plugin.dll",
    "openvino_intel_npu_plugin.dll",
]


def stage(dest, voice, encoder=None, native_only=False):
    dest.mkdir(parents=True, exist_ok=False)
    notices = dest / "licenses"
    notices.mkdir()
    shutil.copytree(voice, dest / "voice")
    manifest = dest / "voice/manifest.json"
    spec = json.loads(manifest.read_text(encoding="utf-8"))
    for role, file in [
        ("english_cmu_dict", "cmudict.bin"),
        ("english_pos_tagger", "pos_tagger.bin"),
        ("english_g2p_model", "english_g2p.bin"),
    ]:
        target = dest / "voice/models" / file
        shutil.copy2(ROOT / ".cache/genie/third_party/english" / file, target)
        spec["models"].append(
            dict(
                role=role,
                file="models/" + file,
                sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
            )
        )
    if encoder:
        target = dest / "voice/models/roberta.onnx"
        shutil.copy2(encoder, target)
        with target.open("rb") as stream:
            next(x for x in spec["models"] if x["role"] == "roberta")["sha256"] = (
                hashlib.file_digest(stream, "sha256").hexdigest()
            )
    manifest.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    for name in ("Manbolize.exe", "ManbolizeCore.dll"):
        shutil.copy2(ROOT / "build/Release" / name, dest)
    if not native_only:
        shutil.copy2(ROOT / "studio/target/release/ManbolizeStudio.exe", dest)
        write_notice(notices / "Studio-dependencies.txt")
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
    p.add_argument("--name", default="Manbolize")
    p.add_argument("--voice", type=Path, default=ROOT / "artifacts/mambo-reference-voice")
    p.add_argument("--encoder", type=Path, help="Experimental replacement RoBERTa ONNX")
    p.add_argument("--native-only", action="store_true", help="Stage a development fixture")
    p.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    args = p.parse_args()
    if Path(args.name).name != args.name or args.name in (".", ".."):
        p.error("--name must be a single directory name within --output-dir")
    stage(args.output_dir / args.name, args.voice, args.encoder, args.native_only)
