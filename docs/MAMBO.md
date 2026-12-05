# Build and validate fixed voices

Use the [Windows development environment](BUILD.md#prepare-and-build) from the repository root. The Mambo source archive and extracted checkpoint and recording digests are in the [voice record](voices/mambo.txt). The paired v1.2.1 checkpoints use GPT-SoVITS v2. The reference is a 5.177 s, 48 kHz mono PCM recording.

## Rebuild Mambo

Use the [CalVer release build](RELEASE.md#build-a-local-release-candidate) for the automated CPU-only rebuild with the pinned conversion dependencies. The commands below expose the intermediate steps and physical Intel validation.

```powershell
& $py -m pip install transformers==4.41.1 librosa==0.10.2.post1 scipy==1.13.1 torchmetrics==1.5.2 einops==0.8.1 cn2an==0.5.23 pypinyin==0.53.0 jieba-fast==0.53 opencc-python-reimplemented==0.1.7
& $py -m tools.conversion.reference_data
cmake --build build --config Release --target FreezeVoice StageGate -j 4
foreach ($step in 'prepare','capture','native-reference','reference','specialize','sampler','verify') {
    & $py -m tools.conversion.mambo $step
    if ($LASTEXITCODE -ne 0) { throw "Mambo stage failed at $step" }
}
& $py -m tests.hardware.check_semantic_boundary artifacts/mambo-reference-voice
```

The pipeline uses `.cache/mambo` for source and conversion inputs and `artifacts/mambo-work` for intermediate captures and independent CPU oracle runs. After interruption, inspect the manifests and move the partial output of the first incomplete step to a fresh scratch path before retrying. The sampler step reads the aligned acoustic pack at `artifacts/mambo-v2` and writes `artifacts/mambo-reference-voice`, the pack used by the release stage.

The reference encoder applies upstream sentence-final punctuation before phoneme and BERT extraction. Specialization freezes matching reference features, prompt codes and acoustic style. A changed reference requires regenerating these values. The Mambo semantic decoder uses top-k 5, temperature 1 and repetition penalty 1.35, with first-draw EOS masked and categorical sampling using unit exponential noise. Waveform decoding excludes the terminal draw. The semantic-boundary check temporarily expands packed weights to trace real utterances. The verify step compares phones, prompt codes and encoder tensors with the independent reference and requires physical Intel NPU and GPU.

The v2 alignment uses zero-based semantic positional indices and the upstream short-input punctuation and quiet-padding rules. Arc uses explicit FP32 because its default precision changed discrete prompt codes. Fixed HuBERT output avoids shipping reference-only weights. Compare target phones, discrete prompt codes and encoder error before evaluating waveform fidelity. See [reference alignment evidence](PERFORMANCE.md#reference-alignment) and the [pinned source and input lock](../tools/conversion/mambo-inputs.json).

## Reproduce the development formant profile

Use the Python reference dependencies, reference data and native targets from the Mambo commands above. The fallback uses a synthetic Mandarin eSpeak reference and pinned generic v2 weights. The native-text run reuses captured phones and text features to isolate conversion errors. The independent run uses the original FP32 models, g2pW, fixed seeds and FFmpeg resampling. The stage captures require real GPUs and NPUs.

```powershell
& $py -m tools.conversion.fetch_models
& $py -m tools.conversion.prepare_voice
& $py -m tools.conversion.fix_voice
$env:PATH = "$ov/libs;$pwd/build/Release;$env:PATH"
build/Release/StageGate.exe artifacts/formant-fixed artifacts/encoder-captures
& $py -m tools.conversion.reference_v2 --native-text
& $py -m tools.conversion.reference_v2
& $py -m tools.conversion.align_voice
& $py -m tools.conversion.fix_acoustic
build/Release/StageGate.exe artifacts/formant-v2 artifacts/v2-captures
& $py -m tools.conversion.check_reference artifacts/reference artifacts/v2-captures
```

Select fresh output folders or move old outputs aside before reproducing steps with fixed paths. The diagnostic `python -m tools.diagnostics.probe_bert NPU GPU` compares original and adapted text features and isolates compile and inference errors. Use `--model artifacts/formant-fixed/models/roberta.onnx` with the retained equivalent text encoder.

## Reuse a prepared profile

Supported profile IDs are `mambo` and `formant`. A pack contains `files.json`, `voice/manifest.json`, graph and weight files, the matching reference WAV and transcript, and notices. Verify the source grant before assembling the inventory. An inventory digest establishes file integrity. The record under `voice/RIGHTS.txt` describes the separate authorization.

Set `$package` to a verified [development stage](BUILD.md#build-a-development-distribution). Run `& $py -m tools.packaging.export_voice $package artifacts/voice-only` to export the voice data. Turn off HTTP and open the pack's `files.json` in the voice picker, or run `Manbolize.exe --profile D:\path\to\files.json`. Selection is session-local. Open the installed app's own `files.json` to restore its default voice. Conversion is required before an authorized training checkpoint can be used.
