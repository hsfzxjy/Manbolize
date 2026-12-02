# Evidence and optimization protocol

## Reproducible reference

Pin model architecture, source revision, original and converted file hashes, voice profile/reference provenance, frontend, decoding options, seed if controllable, sample rate, hardware, OS, driver and runtime versions. Establish reference outputs from a known-good implementation. Preserve an unmodified baseline. Test the same text and settings across candidates. Keep audio and large artifacts outside Git; record their paths and hashes.

Build a small fast smoke corpus and a more extensive holdout corpus. Include natural Chinese narration, numbers, dates, polyphonic characters, mixed Latin text, pauses/punctuation, very short and long inputs, and chunk boundaries. Use lawful inputs; do not include private user data. Calibration data must be separate from holdout. Expand only when failures or coverage justify it.

## Measure the whole product

| Metric | Method / caveats |
|---|---|
| Download bytes | Actual archive/installer plus required separate downloads |
| Installed bytes | Required files after setup; include all model/frontend/runtime dependencies |
| First-run cache bytes | Report separately; also report total footprint after first synthesis |
| Model bytes | Per-component actual packed file size, not theoretical bit counts |
| Cold start | Fresh process/model load; distinguish first compile/cache creation and cached startup |
| Warm latency | Time to first playable output where applicable; full completion latency |
| RTF | Wall time / audio duration; lower is better; include duration changes |
| Throughput | Fixed corpus, repeated runs and reported variability |
| Memory | Peak process working set/commit; device memory if reliable; account for shared memory |
| Energy | Only report with documented reliable instrumentation; otherwise NOT RUN |
| Device execution | Physical device, stage, profiling/execution evidence, fallback; distinguish requested device from actual |
| Reliability | Failures/timeouts, repeated requests, clean-machine/install and fallback outcomes |

Measure representative short, medium and long inputs, separate cold and warm, use multiple runs when useful, record median and variability. Hold hardware and configuration constant for comparisons. Avoid making claims from a single unusually favorable run. Do not compare unlike voice variants as if they were identical.

## Quality gates

1. Verify stage-level numerical parity where deterministic (shapes, alignment, masks, conditioning, embeddings, spectrograms, cached values). Numerical tolerance must be justified per stage. Generated tokens/audio may diverge under sampling; do not require impossible bit equality across devices.
2. Check end-to-end validity: correct duration range, no empty output, NaNs, unexpected clipping, premature stops, excessive silence, repetitions or truncated words. Confirm language frontend correctness on representative cases.
3. Use ASR-based CER and speaker similarity where suitable models can run locally with legitimate assets; report model/version and limitations. Objective scores are not a guarantee of perceived similarity, pronunciation or prosody.
4. Preserve labeled baseline/candidate audio and a short blind A/B review set covering common failures. Do not claim listening tests by humans unless actually performed. Mark subjective fidelity as pending if no reliable review is possible. Do not block all development waiting for subjective review; keep the conservative baseline as the release default if significant uncertainty remains.
5. Establish explicit provisional thresholds after baseline measurement; explain them and freeze before candidate selection to avoid cherry-picking. Reject clear regressions even if footprint improves. Report quality tradeoffs and regressions rather than collapsing everything into one score.

## Quantization experiment matrix

Begin with a component inventory and sensitivity sweep. Only try precisions supported by the actual conversion/runtime backend, and record unsupported cases rather than pretending success. Potential axes: FP16/BF16, INT8/INT4 weight-only, activation PTQ, mixed precision, group size, calibration, selected unquantized layers, fixed-reference constants, graph transformations. Test actual compiled path; quantized storage need not mean low-precision execution. If further compression or small-scale distillation is justified, compare cost, compatibility and quality first.

Record each candidate with exact script/parameters, affected components, calibration and test sets, source/candidate artifact hash and size, real device placement, quality/latency/memory results and accept/reject reason. Where no physical device is available, explicitly mark device validation BLOCKED; CPU results must not imply NPU compatibility. Favor small isolated experiments before combining winning configurations.

Maintain a Pareto set for complete installed size vs voice quality, actual heterogeneous execution and RTF. Do not select a default that is smaller only because necessary assets are downloaded or offloaded. Preserve a reproducible known-good baseline, conservative fallback and best candidate. Prefer highest-confidence practical optimization, then stop experiments with diminishing returns.
