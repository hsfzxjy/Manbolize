# Performance and fidelity

## Reproduce and measure

Use a pinned package, voice and runtime. Record source, graph and weight hashes, hardware, drivers, settings and seed when controllable. Compare the same real Mandarin text, speed and sampling settings. Include short and multi-segment inputs, polyphonic words, punctuation, dates, numerals and mixed Latin text. Keep calibration separate from holdout. Track each stage, first playable PCM and device position, full latency, real-time factor (elapsed/audio), failures, peak working set, download and installed sizes, and first-run cache growth. Separate fresh-process readiness from cached starts and record run count and variability. Identify actual device execution and fallbacks. Only report energy or device transfers from reliable instrumentation.

```powershell
& $py -m benchmarks.benchmark dist/Manbolize-Mambo artifacts/new-dual-routes --repeats 2
& $py -m benchmarks.seeded_speech dist/Manbolize-Mambo artifacts/new-dual-holdout --seeds 4177 --holdout
& $py -m benchmarks.profile_routes dist/Manbolize-Mambo artifacts/new-profile --trials move4 cpu gpu npu
```

The four-route script launches a fresh process per route with a System32-only PATH. Single-device cases omit the other plugin using temporary hardlinks. HTTP timings end after synthesis. For first audio and transport use the GUI and endpoint checks in [Build](BUILD.md#test-entry-points). For stage timings set `MANBOLIZE_PROFILE` to an absolute NDJSON path, or use the seeded profiler. Compare copy, thread and I/O binding variants with `-DMANBOLIZE_EXPERIMENTS=ON` and stage that build separately. Use `--trials copy4 move4 move2 move6` or `--trials move4 bind4`. Build distributions with `MANBOLIZE_EXPERIMENTS=OFF`.

For plugin profiling set the package directory on PATH, then run `build/Release/StageGate.exe PACKAGE/voice CAPTURES` and `python -m benchmarks.profile_accelerators PACKAGE CAPTURES/0 OUTPUT.json`. Use a real input capture. The inference wall time includes synchronization and plugin-private transfers. The diagnostic does time host binding and output materialization separately.

## Representative measured baseline

E31 and E36 ran on a Core Ultra 5 125H, Windows 11 build 22631, 32 GiB RAM, Intel Arc driver 32.0.101.9175, AI Boost 32.0.100.5540, OpenVINO 2026.3.1 and native ONNX Runtime 1.31.0. Each route used two repetitions of three short phrases and one multi-segment passage. The compared stages were the retained [E30 rollback](milestones/003-long-manuscripts.md) and [promoted dual-interface release](milestones/004-shared-core-and-studio.md). RNG was unseeded for the route sweep.

| Route | Median short RTF E30 → dual | Ready seconds E30 → dual | Peak working set E30 → dual | Final NPU / GPU calls |
| --- | ---: | ---: | ---: | ---: |
| CPU | 1.329 → 1.299 | 12.97 → 11.97 | 2.889 → 2.889 GiB | 0 / 0 |
| GPU + NPU + CPU | 1.355 → 1.259 | 10.80 → 15.85 | 3.122 → 3.124 GiB | 11 / 10 |
| GPU + CPU | 1.473 → 1.421 | 13.02 → 14.63 | 3.018 → 3.020 GiB | 0 / 10 |
| NPU + CPU | 1.351 → 1.044 | 10.35 → 10.81 | 2.943 → 2.944 GiB | 11 / 0 |

The full Intel route had no fallback and the single-device cases reported expected fallback. Its long passage took 10.26 s for 12.65 s of audio. The matched four-segment seed-4177 trial (E33) is the stronger estimate of the decoder change. Removing copies reduced first playable PCM from 3.122 to 2.003 s, synthesis from 15.561 to 12.323 s, and process CPU time from 4.445 to 3.367 s with identical WAVs. Two threads changed hashes and were slower. Six matched the hashes and were slower. Predictive I/O binding retried invalid shapes, was slower on the matched run and changed two of three mixed-length WAVs. Keep four threads and ordinary allocation.

The separate E36 plugin probe measured median inference and synchronization of 24.25 ms for RoBERTa on the NPU and 1.045 ms for the FP32 semantic encoder on Arc. Profiling affected startup. No direct bus transfer, system driver cache delta or energy measurement was made. The matching device reports and route results are retained locally under `artifacts/refactor-final-routes` and `artifacts/refactor-accelerators-counters.json`.

Studio workspace measurements track first committed take, Web Audio progress, full generation, one-segment updates, and persistence separately. Compare first-audio timestamps using the same measurement point. For fidelity, compare assembled PCM and the inter-segment gaps with a seeded baseline at 1×. At other speeds, Studio applies Sonic per take and Classic and HTTP apply Sonic continuously. See the [workspace measurements and paired WAV](milestones/008-studio-workspaces.md#measurements).

## Compression evidence

Compare deterministic parity where it applies, including phonemes, masking, prompt codes, tensor tolerance and the autoregressive trajectory. Validate actual WAV duration, clipping, silence, pronunciation and truncation. Compare same-text ASR edits and ECAPA similarity where useful, including numeral-format effects. Use blinded listening for prosody and voice identity. Freeze quality gates before choosing a smaller candidate. Count actual packed bytes and cache growth, and verify execution separately from storage precision.

| Experiment | Result |
| --- | --- |
| Formant RoBERTa W8 (E07) | 300,464,232 bytes vs 598,973,843. Passed .025 relative L2 and .999 cosine on four stage holdouts. |
| Formant RoBERTa group-32 INT4 (E07) | 169,393,740 bytes. Relative L2 .124–.150. Rejected. |
| Formant encoder activation QDQ (E09) | Full Conv/MatMul changed 32 of 133 prompt codes. Projection-only preserved codes and exceeded the .025 feature error gate. CPU-only experiments. |
| Formant AR INT8 (E13) | Per-row exceeded .025 logit error at .03419. Group-32 stored 97,894,854 bytes, max error .01168, min top-five overlap four across 27 comparisons. Combined Compact increased held-out transcription edits. |
| Reference-aligned Mambo W8 (E23–E24) | About 281 MB smaller ZIP and 10/11 identical seeded WAV pairs. The multi-segment holdout changed and ASR edits increased. The release retains the conservative encoder. |

To reproduce Mambo W8, run `python -m tools.conversion.quantize_bert --source artifacts/mambo-reference-voice/models/roberta.onnx --out artifacts/new-w8/roberta.onnx` after creating the output directory, then stage with `--encoder` and run `benchmarks.seeded_speech` on both packages. Compare WAV hashes for seeds 731 and 1949 and holdout seed 4177. The formant recipes use [formant inputs and captures](MAMBO.md#reproduce-the-development-formant-profile). Run the same quantizer with defaults, or `tools.conversion.quantize_int4`, `tools.conversion.quantize_encoder`, and `tools.conversion.quantize_ar` with defaults or `--group 32`. Preserve per-run JSON and compare held-out audio.

The optional listening tool is `python -m benchmarks.review_audio BASE CANDIDATE OUTPUT`. Install `faster-whisper==1.2.1 speechbrain==1.0.3 torchaudio==2.3.0` and run `python -m benchmarks.qa_assets asr speaker` for local QA assets. Then use `benchmarks.asr` on a synthesis report directory and `benchmarks.speaker_score REFERENCE CANDIDATE`. Use identical text across runs. The E20 paired tempo probe kept a 220 Hz tone within 219.983–220.033 Hz at all six GUI speeds, with at most 0.64% relative duration error on the speech sample. Human acceptance remains open.
