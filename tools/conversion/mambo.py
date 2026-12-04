"""Download, convert and validate the project-authorized MamboTTS v1.2.1 voice."""

import argparse
import collections
import hashlib
import os
import pickle
import shutil
import subprocess
import sys
import types
import zipfile
from pathlib import Path

from tools.conversion.fetch_models import ROOT
from tools.conversion.inputs import MAMBO

CACHE = ROOT / ".cache/mambo"
ART = ROOT / "artifacts/mambo-work"
BASE = ART / "base"
FIXED = ART / "fixed"
CAP = ART / "captures"
ORACLE = ART / "reference-v2"
NATIVE = ART / "native-reference"
ALIGNED = ART / "aligned-v2"
ACOUSTIC = ROOT / "artifacts/mambo-v2"
VOICE = ROOT / "artifacts/mambo-reference-voice"
EXPORT = CACHE / "export"
S1 = CACHE / "manbo-e10.ckpt"
S2 = CACHE / "s2-data.pth"
SOURCE = MAMBO["mambo_release"]
FFMPEG_ARCHIVE = "ffmpeg-9.1-full_build.zip"
FFMPEG_SHA = "f9a83be8f97b8989a223a15e4af234accd0842bacf7c126af5a3aae759785e48"


def ffmpeg(work):
    from tools.build.bootstrap import retrieve

    archive = CACHE / FFMPEG_ARCHIVE
    retrieve(
        f"https://github.com/GyanD/codexffmpeg/releases/download/9.1/{FFMPEG_ARCHIVE}",
        archive,
        FFMPEG_SHA,
    )
    with zipfile.ZipFile(archive) as z:
        (entry,) = [name for name in z.namelist() if name.endswith("/bin/ffmpeg.exe")]
        with z.open(entry) as source, (work / "ffmpeg.exe").open("xb") as target:
            shutil.copyfileobj(source, target)


def data_checkpoint():
    import torch

    class Params:
        pass

    class Reader(pickle.Unpickler):
        def find_class(self, module, name):
            return {
                ("utils", "HParams"): Params,
                ("collections", "OrderedDict"): collections.OrderedDict,
                ("torch", "HalfStorage"): torch.HalfStorage,
                ("torch._utils", "_rebuild_tensor_v2"): torch._utils._rebuild_tensor_v2,
            }[(module, name)]

    def plain(obj):
        if isinstance(obj, Params):
            return plain(vars(obj))
        if isinstance(obj, dict):
            return {k: plain(v) for k, v in obj.items()}
        return obj

    reader = types.SimpleNamespace(Unpickler=Reader, __name__="mambo_checkpoint")
    obj = torch.load(CACHE / "manbo_e8_s168.pth", map_location="cpu", pickle_module=reader)
    cfg = plain(obj["config"])
    assert cfg["model"]["version"] == "v2" and obj["weight"][
        "enc_p.text_embedding.weight"
    ].shape == (732, 192)
    torch.save({"config": cfg, "weight": obj["weight"]}, S2)


def prepare(native):
    from tools.build.bootstrap import retrieve
    from tools.conversion.prepare_voice import convert, assemble
    from tools.conversion.fix_voice import freeze

    archive = CACHE / "release.zip"
    retrieve(SOURCE["url"], archive, SOURCE["sha256"])
    with zipfile.ZipFile(archive) as z:
        for name, digest in SOURCE["files"].items():
            path = CACHE / name
            data = z.read("MamboTTS-v1.2.1-full/models/" + name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(name)
            path.write_bytes(data)
    data_checkpoint()
    EXPORT.mkdir(exist_ok=True)
    shutil.copyfile(CACHE / "refer.wav", EXPORT / "prompt.wav")
    (EXPORT / "prompt.txt").write_text(SOURCE["transcript"], encoding="utf-8")
    convert(EXPORT, S1, S2)
    assemble(EXPORT, "mambo", BASE)
    shutil.copyfile(ROOT / "docs/voices/mambo.txt", BASE / "RIGHTS.txt")
    freeze(BASE, FIXED, ART / "conditioning", native)


def capture(voice, folder, native=ROOT / "build/Release", *, cpu=False):
    import openvino

    env = dict(
        os.environ,
        PATH=os.pathsep.join(
            [
                str(Path(openvino.__file__).parent / "libs"),
                str(native),
                os.environ["PATH"],
            ]
        ),
    )
    subprocess.run(
        [native / "StageGate.exe", voice, folder, *(["--cpu-capture"] if cpu else [])],
        env=env,
        check=True,
    )


def build_voice(work, voice, native):
    """Use the same recorded reference and graph transforms as the verified Mambo pack."""
    work = work.resolve()
    voice = voice.resolve()
    if voice.exists():
        raise FileExistsError(voice)
    work.mkdir(parents=True, exist_ok=False)
    from tools.conversion.reference_data import fetch_reference

    fetch_reference()
    ffmpeg(work)
    env = dict(os.environ, PATH=str(work) + os.pathsep + os.environ["PATH"])
    for step in (
        "prepare",
        "capture",
        "native-reference",
        "reference",
        "specialize",
        "sampler",
        "verify",
    ):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "tools.conversion.mambo",
                step,
                "--work",
                work,
                "--voice",
                voice,
                "--native",
                native.resolve(),
                "--cpu",
            ],
            cwd=ROOT,
            env=env,
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "step",
        choices=[
            "prepare",
            "capture",
            "reference",
            "native-reference",
            "specialize",
            "sampler",
            "verify",
        ],
    )
    parser.add_argument("--work", type=Path)
    parser.add_argument("--voice", type=Path, default=VOICE)
    parser.add_argument("--native", type=Path, default=ROOT / "build/Release")
    parser.add_argument(
        "--cpu", action="store_true", help="Capture CPU feeds and verify without accelerators"
    )
    args = parser.parse_args()
    step = args.step
    if args.work:
        ART = args.work.resolve()
        BASE, FIXED, CAP, ORACLE, NATIVE, ALIGNED, ACOUSTIC = (
            ART / d
            for d in (
                "base",
                "fixed",
                "captures",
                "reference-v2",
                "native-reference",
                "aligned-v2",
                "mambo-v2",
            )
        )
        EXPORT = ART / "export"
    VOICE = args.voice.resolve()
    CACHE.mkdir(exist_ok=True, parents=True)
    ART.mkdir(parents=True, exist_ok=True)
    if step == "prepare":
        prepare(args.native.resolve())
    elif step == "capture":
        capture(FIXED, CAP, args.native.resolve(), cpu=args.cpu)
    elif step in ("reference", "native-reference"):
        from tools.conversion.reference_v2 import run

        native = step == "native-reference"
        run(
            native,
            reference=EXPORT / "prompt.wav",
            checkpoints=(S1, S2),
            out=NATIVE if native else ORACLE,
            captures=CAP,
        )
    elif step == "specialize":
        from tools.conversion.align_voice import build as align
        from tools.conversion.fix_acoustic import build as acoustic

        align(FIXED, ALIGNED, ORACLE, NATIVE, CAP)
        acoustic(ALIGNED, ACOUSTIC, ORACLE, ART / "acoustic-gate-v2.json")
    elif step == "sampler":
        from tools.conversion.semantic_sampler import build

        build(ACOUSTIC, VOICE, reference=True)
    else:
        from tools.conversion.check_reference import check

        final = ART / "reference-captures"
        capture(VOICE, final, args.native.resolve(), cpu=args.cpu)
        check(ORACLE, final)
