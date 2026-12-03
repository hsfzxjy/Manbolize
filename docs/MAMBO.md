# Rebuild the Mambo voice

Run in the repository root with the development environment, native tools and reference data from [BUILD.md](BUILD.md). The tagged source archive and each extracted input are checked against the digests in [the voice record](voices/mambo.txt). The reference WAV is 48 kHz mono PCM and lasts 5.177 seconds. The pinned release contains a GPT semantic checkpoint and a SoVITS v2 acoustic checkpoint.

```powershell
$py = ".venv/Scripts/python.exe"
foreach ($step in 'prepare','capture','native-reference','reference','specialize','sampler','verify') {
    & $py tools/mambo.py $step
    if ($LASTEXITCODE -ne 0) { throw "Mambo stage failed at $step" }
}
```

Downloads and conversion inputs live in `.cache/mambo`. Native stage captures and the independent upstream CPU renders live in `artifacts/mambo-work`. The source transcript is preserved verbatim. The upstream Mandarin reference encoder adds sentence-final punctuation before phoneme and BERT extraction. Specialization freezes the resulting reference features, prompt codes and acoustic style. Target text, semantic generation and waveform decoding run for every request. The verification step compares real target phonemes, prompt codes and encoder tensors against upstream and exercises both physical Intel devices.

The final data directory is `artifacts/mambo-reference-voice`. The semantic decoder uses the pinned reference settings (top-k 5, temperature 1, repetition penalty 1.35), excludes EOS on the first draw and uses categorical sampling via unit exponential noise. The native token boundary excludes the terminal draw before waveform decoding. Run `tools/check_semantic_boundary.py artifacts/mambo-reference-voice` to trace that boundary on six real utterances. The diagnostic temporarily expands the same packed weights so it can observe the generated tokens.

Conversion stages create distinct output directories. After an interruption inspect their logs and manifests, retain completed inputs and restart the first incomplete stage with its partial output moved to a separate repository-local directory.
