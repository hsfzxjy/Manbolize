"""Fetch and verify development-only evaluation data in the repository."""

import argparse
from tools.conversion.fetch_models import ROOT, fetch

ASR = "Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120"
SPEAKER = "speechbrain/spkrec-ecapa-voxceleb/resolve/0f99f2d0ebe89ac095bcc5903c4dd8f72b367286"
SETS = {
    "asr": [
        (ASR, "config.json", "e5047537059bd8f182d9ca64c470201585015187"),
        (ASR, "model.bin", "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
        (ASR, "tokenizer.json", "7818adb6de9fa3064d3ff81226fdd675be1f6344"),
        (ASR, "vocabulary.txt", "c9074644d9d1205686f16d411564729461324b75"),
    ],
    "speaker": [
        (
            SPEAKER,
            "embedding_model.ckpt",
            "0575cb64845e6b9a10db9bcb74d5ac32b326b8dc90352671d345e2ee3d0126a2",
        ),
        (SPEAKER, "hyperparams.yaml", "70e4cd0beb74ca08a2df9de6bd79d938670a4d15"),
    ],
}

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("sets", nargs="+", choices=SETS.keys())
    for group in p.parse_args().sets:
        for item in SETS[group]:
            fetch(item, ROOT / ".cache" / group)
