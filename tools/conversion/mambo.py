"""Download, convert and validate the project-authorized MamboTTS v1.2.1 voice."""

import argparse
import collections
import hashlib
import os
import pickle
import shutil
import subprocess
import types
import zipfile
from pathlib import Path

from tools.conversion.fetch_models import ROOT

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
ARCHIVE = "8c4e67356a34a347628deeb99680db16ab5daf8f3321cf6e4cd97ebbcdd8bbe3"
URL = "https://github.com/Tsukimisaka/MamboTTS/releases/download/v1.2.1/MamboTTS-v1.2.1-full.zip"
FILES = {
    "manbo-e10.ckpt": "426ac73fe84a8597f60254fe915830f0c3e2412ee41df9d09899911b08911df4",
    "manbo_e8_s168.pth": "80668f169f2c12912adcbbaf5476591b1bff2e35a7f72bc05822baaec1b88073",
    "refer.wav": "8e9c9363e3abc02486012b3c889dc73540aebf044019de4426266c19099658c3",
}
TRANSCRIPT = "大家好，欢迎来到我的频道，今天给大家分享一个有趣的内容"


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


def prepare():
    from tools.build.bootstrap import retrieve
    from tools.conversion.prepare_voice import convert, assemble
    from tools.conversion.fix_voice import freeze

    archive = CACHE / "release.zip"
    retrieve(URL, archive, ARCHIVE)
    with zipfile.ZipFile(archive) as z:
        for name, digest in FILES.items():
            path = CACHE / name
            data = z.read("MamboTTS-v1.2.1-full/models/" + name)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(name)
            path.write_bytes(data)
    data_checkpoint()
    EXPORT.mkdir(exist_ok=True)
    shutil.copyfile(CACHE / "refer.wav", EXPORT / "prompt.wav")
    (EXPORT / "prompt.txt").write_text(TRANSCRIPT, encoding="utf-8")
    convert(EXPORT, S1, S2)
    assemble(EXPORT, "mambo", BASE)
    shutil.copyfile(ROOT / "docs/voices/mambo.txt", BASE / "RIGHTS.txt")
    freeze(BASE, FIXED, ART / "conditioning")


def capture(voice, folder):
    import openvino

    env = dict(
        os.environ,
        PATH=os.pathsep.join(
            [
                str(Path(openvino.__file__).parent / "libs"),
                str(ROOT / "build/Release"),
                os.environ["PATH"],
            ]
        ),
    )
    subprocess.run([ROOT / "build/Release/StageGate.exe", voice, folder], env=env, check=True)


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
    step = parser.parse_args().step
    CACHE.mkdir(exist_ok=True)
    ART.mkdir(parents=True, exist_ok=True)
    if step == "prepare":
        prepare()
    elif step == "capture":
        capture(FIXED, CAP)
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
        capture(VOICE, final)
        check(ORACLE, final)
