"""Compare same-sentence generated voices against the official CPU reference."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np
from scipy.signal import resample_poly
import torch
from speechbrain.lobes.features import Fbank
from speechbrain.lobes.models.ECAPA_TDNN import ECAPA_TDNN
from speechbrain.processing.features import InputNormalization

from tools.conversion.fetch_models import ROOT


def score(reference, candidates):
    torch.set_num_threads(4)
    bank = Fbank(n_mels=80).eval()
    norm = InputNormalization(norm_type="sentence", std_norm=False).eval()
    model = ECAPA_TDNN(
        input_size=80,
        channels=[1024, 1024, 1024, 1024, 3072],
        kernel_sizes=[5, 3, 3, 3, 1],
        dilations=[1, 2, 3, 4, 1],
        attention_channels=128,
        lin_neurons=192,
    ).eval()
    model.load_state_dict(
        torch.load(
            ROOT / ".cache/speaker/embedding_model.ckpt", weights_only=True, map_location="cpu"
        )
    )

    @torch.inference_mode()
    def embedding(path):
        with wave.open(str(path), "rb") as f:
            assert (f.getframerate(), f.getsampwidth(), f.getnchannels()) == (32000, 2, 1)
            raw = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype("float32") / 32768
        sample = torch.from_numpy(resample_poly(raw, 1, 2))[None]
        lengths = torch.ones(1)
        return model(norm(bank(sample), lengths), lengths).flatten()

    records = json.loads((reference / "report.json").read_text(encoding="utf-8"))
    original = [embedding(reference / f"{i}.wav") for i in range(len(records))]
    for folder in candidates:
        rows = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        assert [r["text"] for r in records] == [r["text"] for r in rows]
        result = [
            dict(
                text=row["text"],
                cosine=float(
                    torch.cosine_similarity(original[i], embedding(folder / f"{i}.wav"), dim=0)
                ),
            )
            for i, row in enumerate(rows)
        ]
        (folder / "speaker.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(folder.name, [round(r["cosine"], 4) for r in result], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("reference", type=Path)
    p.add_argument("candidates", nargs="+", type=Path)
    a = p.parse_args()
    score(a.reference, a.candidates)
