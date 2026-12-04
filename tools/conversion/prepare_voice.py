"""Build the development fallback from the pinned generic v2 weights."""

import ctypes as ct
import os
import subprocess
import sys
import wave

from tools.conversion.fetch_models import FILES, ROOT, fetch

CACHE = ROOT / ".cache"
MODELS = CACHE / "models"
OUT = ROOT / "artifacts" / "formant"
REFERENCE = "清晨的阳光照进窗台，我们慢慢走过小桥。"


def reference(folder):
    import espeakng_loader as espeak

    # This is only the conditioning clip. All target sentences run through GPT-SoVITS.
    lib = ct.CDLL(espeak.get_library_path())
    rate = lib.espeak_Initialize(2, 0, os.fsencode(espeak.get_data_path()), 0)
    if rate <= 0 or lib.espeak_SetVoiceByName(b"cmn") != 0:
        raise RuntimeError("Mandarin formant voice unavailable")
    pcm = bytearray()

    @ct.CFUNCTYPE(ct.c_int, ct.POINTER(ct.c_short), ct.c_int, ct.c_void_p)
    def collect(samples, count, events):
        if samples and count:
            pcm.extend(ct.string_at(samples, count * 2))
        return 0

    lib.espeak_SetSynthCallback(collect)
    data = REFERENCE.encode()
    status = lib.espeak_Synth(data, len(data) + 1, 0, 1, 0, 1, None, None)
    lib.espeak_Terminate()
    if status or len(pcm) < rate * 2:
        raise RuntimeError("Reference synthesis failed")
    with wave.open(str(folder / "prompt.wav"), "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(pcm)
    (folder / "prompt.txt").write_text(REFERENCE, encoding="utf-8")


def convert(folder, ckpt, pth):
    source = CACHE / "converter"
    pin = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if pin != "276da5c73bfa7aee58a3da1f2f785c53adf43979":
        raise ValueError("Unexpected converter revision")
    src = source / "src" / "genie_tts"
    sys.path.insert(0, str(src))
    from Converter.v2.EncoderConverter import EncoderConverter
    from Converter.v2.T2SConverter import T2SModelConverter
    from Converter.v2.VITSConverter import VITSConverter

    graph = src / "Data/v2/Models"
    keys = src / "Data/v2/Keys"
    tmp = folder.parent / (folder.name + "-conversion")
    tmp.mkdir(exist_ok=True)
    T2SModelConverter(
        ckpt,
        graph / "t2s_stage_decoder_fp32.onnx",
        graph / "t2s_first_stage_decoder_fp32.onnx",
        keys / "t2s_onnx_keys.txt",
        str(folder),
        str(tmp),
    ).run_full_process()
    VITSConverter(
        pth, graph / "vits_fp32.onnx", keys / "vits_onnx_keys.txt", str(folder), str(tmp)
    ).run_full_process()
    EncoderConverter(ckpt, pth, graph / "t2s_encoder_fp32.onnx", str(folder)).run_full_process()


def assemble(folder, name, out):
    for item in FILES[2:]:
        fetch(item)
    native = CACHE / "genie"
    subprocess.run(
        [
            sys.executable,
            native / "tools/deploy/make_voice_package.py",
            "--name",
            name,
            "--tts-models",
            folder,
            "--weights",
            "fp16",
            "--hubert",
            MODELS / "GenieData/chinese-hubert-base",
            "--roberta",
            MODELS / "GenieData(Optional)/RoBERTa",
            "--g2pm",
            native / "third_party/g2pm/g2pm.bin",
            "--jieba",
            native / "third_party/jieba/jieba.bin",
            "--reference",
            folder / "prompt.wav",
            "--reference-text",
            folder / "prompt.txt",
            "--output",
            out,
        ],
        check=True,
    )
    from tools.conversion.bert import adapt

    adapt(out)


if __name__ == "__main__":
    for item in FILES[:2]:
        fetch(item)
    folder = CACHE / "v2-export"
    folder.mkdir(exist_ok=True)
    reference(folder)
    convert(folder, *(MODELS / entry[1] for entry in FILES[:2]))
    assemble(folder, "formant", OUT)
