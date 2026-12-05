# Performance and fidelity

## Reproduce and measure

Use a pinned package, voice and runtime. Record source, graph and weight hashes, hardware, drivers, settings and seed when controllable. Compare the same real Mandarin text, speed and sampling settings. Include short and multi-segment inputs, polyphonic words, punctuation, dates, numerals and mixed Latin text. Keep calibration separate from holdout. Track each stage, first playable PCM and device position, full latency, real-time factor (elapsed/audio), failures, peak working set, download and installed sizes, and first-run cache growth. Separate fresh-process readiness from cached starts and record run count and variability. Identify actual device execution and fallbacks. Only report energy or device transfers from reliable instrumentation.

Set `$package` to a verified staged or extracted package as in [Build](BUILD.md#build-a-development-distribution). Use fresh output paths.

```powershell
& $py -m benchmarks.benchmark $package artifacts/new-dual-routes --repeats 2
& $py -m benchmarks.seeded_speech $package artifacts/new-dual-holdout --seeds 4177 --holdout
& $py -m benchmarks.profile_routes $package artifacts/new-profile --trials move4 cpu gpu npu
```

The four-route script launches a fresh process per route with a System32-only PATH. Single-device cases omit the other plugin using temporary hardlinks. HTTP timings end after synthesis. For first audio and transport use the GUI and endpoint checks in [Build](BUILD.md#test-entry-points). For stage timings set `MANBOLIZE_PROFILE` to an absolute NDJSON path, or use the seeded profiler. Compare copy, thread and I/O binding variants with `-DMANBOLIZE_EXPERIMENTS=ON` and stage that build separately. Use `--trials copy4 move4 move2 move6` or `--trials move4 bind4`. Build distributions with `MANBOLIZE_EXPERIMENTS=OFF`.

For plugin profiling set the package directory on PATH, then run `build/Release/StageGate.exe PACKAGE/voice CAPTURES` and `python -m benchmarks.profile_accelerators PACKAGE CAPTURES/0 OUTPUT.json`. Use a real input capture. The inference wall time includes synchronization and plugin-private transfers. The diagnostic does time host binding and output materialization separately.

## Historical native baselines

E31 and E36 ran on a Core Ultra 5 125H, Windows 11 build 22631, 32 GiB RAM, Intel Arc driver 32.0.101.9175, AI Boost 32.0.100.5540, OpenVINO 2026.3.1 and native ONNX Runtime 1.31.0. Each route used two repetitions of three short phrases and one multi-segment passage. The sweep compared the E30 long-manuscript package at `73bed8d` with the first native and Studio distribution at `3654f95`. See [historical package identities](RELEASE.md#historical-package-validation). RNG was unseeded for the route sweep.

| Route | Median short RTF E30 → dual | Ready seconds E30 → dual | Peak working set E30 → dual | Final NPU / GPU calls |
| --- | ---: | ---: | ---: | ---: |
| CPU | 1.329 → 1.299 | 12.97 → 11.97 | 2.889 → 2.889 GiB | 0 / 0 |
| GPU + NPU + CPU | 1.355 → 1.259 | 10.80 → 15.85 | 3.122 → 3.124 GiB | 11 / 10 |
| GPU + CPU | 1.473 → 1.421 | 13.02 → 14.63 | 3.018 → 3.020 GiB | 0 / 10 |
| NPU + CPU | 1.351 → 1.044 | 10.35 → 10.81 | 2.943 → 2.944 GiB | 11 / 0 |

The full Intel route had no fallback and the single-device cases reported expected fallback. Its long passage took 10.26 s for 12.65 s of audio. The matched four-segment seed-4177 trial (E33) is the stronger estimate of the decoder change. Removing copies reduced first playable PCM from 3.122 to 2.003 s, synthesis from 15.561 to 12.323 s, and process CPU time from 4.445 to 3.367 s with identical WAVs. Two threads changed hashes and were slower. Six matched the hashes and were slower. Predictive I/O binding retried invalid shapes, was slower on the matched run and changed two of three mixed-length WAVs. Keep four threads and ordinary allocation.

The separate E36 plugin probe measured median inference and synchronization of 24.25 ms for RoBERTa on the NPU and 1.045 ms for the FP32 semantic encoder on Arc. Profiling affected startup. E32 measured 2.23 s to playable PCM and 2.32 s to an advancing waveOut position. A separate render endpoint probe observed its first actual signal at 3.24 s. Compare these timing points separately.

The upstream comparison truncated around 60 s. E30 processed the 605-character manuscript over HTTP in full, producing 117.03 s of speech with 34 physical calls per accelerator and zero fallback. A CPU disconnect test released the spools and immediately recovered the synthesis slot. Retiring completed scheduler records brought private commit growth from about 12.6 MB to within the 4 MiB gate in the 40,000-task probe. Use `tests.integration.check_long` and `CheckScheduler` to reproduce the current checks. The archived commands and measurements for E02–E37 are available via `git show d2ff00a:worklog/EXPERIMENTS.md`.

## Studio workspace and editor measurements

Measure first committed take, Web Audio progress, full generation, one-segment updates and persistence separately using the [Studio checks](BUILD.md#test-entry-points). At 1×, compare assembled PCM and the inter-segment gaps with a seeded baseline. Studio applies Sonic per take at other speeds. Classic and HTTP apply it continuously.

The historical seeded comparison after adding workspaces used the CalVer rehearsal at `cf228fa` and the workspace version at `e09ddd4`. HTTP and Studio exported the same four-segment, 10.93 s WAV at 1× with seed 4177 and made five NPU and four GPU calls each. Its SHA-256 was `872f48605e092ed7af72b0ebc62504e23534f521dc46dbff02f2e44cc877d926`. The result covered the boundaries of the Mandarin passage in [the streaming check](../tests/integration/check_stream.py). Workspace runs committed the first take in 2.25–3.19 s, and one local regeneration took 2.04 s. Buffering metadata reads reduced the same 7,200-segment reopen fixture from 1.58 s to 10.95 ms.

The switch to inline CodeMirror marks at `099d450` increased the Studio executable by 81,920 bytes and the staged payload by 92,682 bytes including notices. The 108,900-code-unit paste reached native segmentation in 0.586 s in the editor trial, compared with 0.379 s in the earlier workspace run. These figures describe historical stages and their test inputs. See the archived tables via `git show 6592f69:docs/milestones/008-studio-workspaces.md` and `git show 6592f69:docs/milestones/009-studio-segment-coloring.md`.

## Studio parallel synthesis

The local `explore/parallel-synthesis` branch at `e00ec98cd6cf8f5cbd56118748f26fdf4827779b` records the prototype evidence. On the Core Ultra 5 125H, independent four-context synthesis reduced median wall time from 76.31 s to 42.89 s for 86.4 s of audio. First ordered PCM was ready in 3.19 s with first-segment priority, compared with 3.23 s in serial. The prototype matched all 20 segment PCM payloads and recorded overlapping decoder calls. The production integration uses the ordinary-output and random-input mechanisms from `ed0de84` and first-alone scheduling from `c69f4fa`.

A new packaged Studio smoke check on the same host generated four short Mandarin segments under the default policy. The first take committed at 2.29 s, the Web Audio playback clock advanced at 2.53 s, and generation finished at 6.63 s. Three later segments were active together. Studio reported five NPU and four GPU runs including initialization, with no accelerator fallback. This was an application integration check with its own inputs and timing boundaries. See [production test entry points](BUILD.md#test-entry-points).

A focused CPU check through the Studio ABI exercised one, two and four contexts. A short same-seed Mandarin take matched across those configurations and on retry. One active call stopped at a model boundary while its peers completed. A prepared legacy formant voice rendered serially. With the GPU plugin omitted from an isolated stage, the NPU counter advanced and the encoder fell back to CPU.

Deferred checks include second-hardware-class benchmarking, resource-limit testing on small machines, extensive blinded listening and multi-hour endurance. The production smoke check measures a Web Audio clock and take readiness. Audible speaker onset and a matched production throughput comparison remain unmeasured.

## Reference alignment

The [formant reproduction workflow](MAMBO.md#reproduce-the-development-formant-profile) uses the upstream 20240821v2 CPU oracle. In the matched-input trials at `ddb00db`, zero-based positional indices reduced encoder relative L2 from .153–.157 to about 1.8e-7 or below. Reference punctuation and quiet padding yielded 141 prompt codes. Fixed acoustic style matched the reference means and log-scales within 2.57e-7. Explicit FP32 on Arc restored prompt-code parity. Independently prepared formant holdouts matched target phones and prompt codes, with encoder relative L2 .000731–.000928.

The first fixed HuBERT conversion preserved all 205,056 captured float32 values and removed roughly 188 MB of reference-only data. Mambo E16 matched target phones and prompt codes with encoder relative L2 .000612–.000814 and ran seven physical NPU and six GPU calls. The later cold CalVer conversion recorded final encoder relative L2 below .000263 and matched all five seed-4177 holdout WAVs against the rebrand baseline. See [model preparation](MAMBO.md) for the conversion and physical device gates.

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
