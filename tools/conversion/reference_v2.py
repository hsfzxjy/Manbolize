"""Development-only CPU reference from official GPT-SoVITS 20240821v2."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from tests.integration.check_http import TEXTS, measure
from tools.conversion.fetch_models import FILES, ROOT
from tools.conversion.quantize_encoder import CAPTURES, tensor

CACHE = ROOT / ".cache"
MODELS = CACHE / "models"
SOURCE = CACHE / "reference-v2"
REF = CACHE / "v2-export/prompt.wav"
os.environ.update(
    HF_HUB_OFFLINE="1",
    HF_HOME=str(CACHE / "hf"),
    NUMBA_CACHE_DIR=str(CACHE / "numba"),
    TEMP=str(CACHE / "tmp"),
    TMP=str(CACHE / "tmp"),
)
sys.path.insert(0, str(SOURCE / "GPT_SoVITS"))
tempfile.tempdir = str(CACHE / "tmp")


def official_text():
    from transformers import AutoModelForMaskedLM, AutoTokenizer
    from text.cleaner import clean_text
    from text import cleaned_text_to_sequence
    import torch

    models = MODELS / "chinese-roberta-wwm-ext-large"
    work = CACHE / "reference-work"
    g2pw = work / "GPT_SoVITS/text/G2PWModel"
    tokenizer_dir = work / "GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large"
    tokenizer_dir.mkdir(exist_ok=True, parents=True)
    for name in ("config.json", "tokenizer.json"):
        shutil.copyfile(models / name, tokenizer_dir / name)
    if not (g2pw / "g2pW.onnx").exists():
        with zipfile.ZipFile(MODELS / "G2PWModel.zip") as z:
            g2pw.mkdir(parents=True, exist_ok=True)
            for entry in z.infolist():
                if not entry.is_dir():
                    with z.open(entry) as src, (g2pw / Path(entry.filename).name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
    os.chdir(work)
    tok = AutoTokenizer.from_pretrained(tokenizer_dir)
    bert = AutoModelForMaskedLM.from_pretrained(models).eval()

    def features(text):
        ph, repeats, norm = clean_text(text, "zh", "v2")
        ids = torch.tensor(cleaned_text_to_sequence(ph, "v2"))[None]
        raw = bert(**tok(norm, return_tensors="pt"), output_hidden_states=True).hidden_states[-3][
            0, 1:-1
        ]
        return ids, raw.repeat_interleave(torch.tensor(repeats), dim=0), norm

    return features


def run(native_front, *, reference=REF, checkpoints=None, out=None, captures=CAPTURES):
    import librosa
    import numpy as np
    import torch
    from scipy.io import wavfile
    from transformers import HubertConfig, HubertModel
    from AR.models.t2s_model import Text2SemanticDecoder
    from module.models import SynthesizerTrn
    from module.mel_processing import spectrogram_torch

    assert (
        subprocess.check_output(["git", "-C", SOURCE, "rev-parse", "HEAD"], text=True).strip()
        == "a7e38f93f1ad8d263093ca26ce0dea3fb7080ea2"
    )
    torch.set_num_threads(4)
    Path(tempfile.tempdir).mkdir(parents=True, exist_ok=True)
    out = out or ROOT / "artifacts" / ("reference-native-front" if native_front else "reference")
    out.mkdir(exist_ok=True)
    checkpoints = checkpoints or [MODELS / e[1] for e in FILES[:2]]
    s1, s2 = [torch.load(p, map_location="cpu", weights_only=True) for p in checkpoints]
    gpt = Text2SemanticDecoder(s1["config"]).eval()
    gpt.load_state_dict({k.removeprefix("model."): v for k, v in s1["weight"].items()})
    config = s2["config"]
    data = config["data"]
    sr = data["sampling_rate"]
    model = {**config["model"], "semantic_frame_rate": "25hz", "version": "v2"}
    vits = SynthesizerTrn(
        data["filter_length"] // 2 + 1,
        config["train"]["segment_size"] // data["hop_length"],
        n_speakers=data["n_speakers"],
        **model,
    ).eval()
    missing, extra = vits.load_state_dict(s2["weight"], strict=False)
    assert not extra and all(k.startswith("enc_q.") for k in missing), (missing, extra)
    hubert_dir = MODELS / "chinese-hubert-base"
    hubert = HubertModel(HubertConfig.from_pretrained(hubert_dir)).eval()
    ssl_weights = torch.load(
        hubert_dir / "pytorch_model.bin", map_location="cpu", weights_only=True
    )
    # The original checkpoint predates PyTorch's parametrization names.
    conv = "encoder.pos_conv_embed.conv."
    for suffix, new in [
        ("weight_g", "parametrizations.weight.original0"),
        ("weight_v", "parametrizations.weight.original1"),
    ]:
        if conv + new in hubert.state_dict():
            ssl_weights[conv + new] = ssl_weights.pop(conv + suffix)
    hubert.load_state_dict(ssl_weights, strict=True)
    signal, _ = librosa.load(reference, sr=16000)
    silence = np.zeros(int(0.3 * sr), dtype=np.float32)
    pcm = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", reference, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"]
    )
    spec = spectrogram_torch(
        torch.from_numpy(np.frombuffer(pcm, dtype="<f4").copy())[None],
        data["filter_length"],
        sr,
        data["hop_length"],
        data["win_length"],
    )
    with torch.inference_mode():
        ssl = hubert(
            torch.from_numpy(np.concatenate([signal, silence]))[None]
        ).last_hidden_state.transpose(1, 2)
        prompt = vits.extract_latent(ssl)[0, 0][None]
        np.save(out / "ssl.npy", ssl.numpy())
        np.save(out / "prompt.npy", prompt.numpy())
        mask = torch.ones_like(spec[:, :1])
        np.save(out / "style.npy", vits.ref_enc(spec[:, :704] * mask, mask).numpy())
        np.save(out / "ref_audio.npy", np.frombuffer(pcm, dtype="<f4").reshape(1, -1))
        native_codes = torch.from_numpy(tensor(3, "prompts", captures))
        print(
            "Upstream/native conditioning shape",
            list(prompt.shape),
            list(native_codes.shape),
            flush=True,
        )
        features = None if native_front else official_text()
        if features:
            prompt_text = reference.with_suffix(".txt").read_text(encoding="utf-8").strip()
            if prompt_text[-1] not in "，。？！,.?!~:：—…":
                prompt_text += "。"
            refids, refbert, _ = features(prompt_text)
            np.save(out / "ref_seq.npy", refids.numpy())
            np.save(out / "ref_bert.npy", refbert.numpy())
        rows = []
        for i, text in enumerate(TEXTS):
            torch.manual_seed(731 + i)
            begin = time.perf_counter()

            def captured(name):
                return torch.from_numpy(tensor(i + 3, name, captures))

            if features:
                ids, bert, norm = features(text)
            else:
                ids, bert, norm = captured("text_seq"), captured("text_bert"), None
                refids, refbert = captured("ref_seq"), captured("ref_bert")
            all_ids = torch.cat([refids, ids], dim=1)
            all_bert = torch.cat([refbert, bert]).T[None]
            native_ssl_codes = vits.extract_latent(captured("ssl_content"))[0, 0][None]
            x = gpt.ar_text_position(
                gpt.ar_text_embedding(all_ids) + gpt.bert_proj(all_bert.transpose(1, 2))
            )
            target_x = captured("x")
            np.save(out / f"encoder-{i}.npy", x.numpy())
            stage_error = (
                float(torch.linalg.vector_norm(x - target_x) / torch.linalg.vector_norm(target_x))
                if x.shape == target_x.shape
                else None
            )
            t1 = time.perf_counter()
            pred, count = gpt.infer_panel(
                all_ids,
                torch.tensor([all_ids.shape[1]]),
                prompt,
                all_bert,
                top_k=5,
                top_p=1.0,
                temperature=1.0,
                early_stop_num=50 * s1["config"]["data"]["max_sec"],
            )
            t2 = time.perf_counter()
            semantic = pred[:, -count:][:, None]
            np.save(out / f"semantic-{i}.npy", semantic.numpy())

            # Preserve the deterministic mean and log scale before VITS samples latent noise.
            def record_prior(module, args, outputs):
                for label, value in zip(("mean", "logscale"), outputs[1:3]):
                    np.save(out / f"{label}-{i}.npy", value.numpy())

            hook = vits.enc_p.register_forward_hook(record_prior)
            try:
                audio = vits.decode(semantic, ids, [spec], speed=1.0)[0, 0].numpy()
            finally:
                hook.remove()
            audio = audio / max(1.0, float(np.max(np.abs(audio))))
            path = out / f"{i}.wav"
            wavfile.write(path, sr, (np.concatenate([audio, silence]) * 32767).astype(np.int16))
            row = dict(
                text=text,
                normalized=norm,
                seed=731 + i,
                phones=ids.tolist()[0],
                native_phones=captured("text_seq").tolist()[0],
                prompt_shape=list(prompt.shape),
                native_prompt_shape=list(native_codes.shape),
                same_ssl_prompt_differences=int(
                    torch.count_nonzero(native_ssl_codes - native_codes)
                ),
                encoder_relative_l2=stage_error,
                semantic_count=count,
                frontend_s=t1 - begin,
                ar_s=t2 - t1,
                waveform_s=time.perf_counter() - t2,
                **measure(path.read_bytes()),
            )
            rows.append(row)
            (out / "report.json").write_text(
                json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(text, row["seconds"], stage_error, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--native-text",
        action="store_true",
        help="Isolate the official backend by supplying captured native phone/BERT features.",
    )
    run(parser.parse_args().native_text)
