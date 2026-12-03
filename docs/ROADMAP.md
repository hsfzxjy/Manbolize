# Execution roadmap

This is a work queue, not a waterfall. Keep one usable path alive. Every milestone ends with an artifact, reproducible experiment or documented blocker. Update the state and local Git checkpoint as appropriate. Do not require owner review between milestones. Use the remaining time to improve measured outcomes, not enlarge scope.

## Evidence-based milestone status

| Milestone | Result and change in direction |
| --- | --- |
| M00–M03 | The owner authorized the public Mambo checkpoints and recording for this project. MamboTTS v1.2.1 now runs through both Win32 and HTTP with pinned assets, independent upstream comparisons and hardware evidence (E16). |
| M01, M04–M05 | Independently ran the 20240821v2 reference. Corrected positional indices, input punctuation and fixed conditioning after comparisons on real Mandarin. Keep NPU RoBERTa, explicit FP32 GPU semantic encoding, CPU AR/VITS. CPU and both single-accelerator fallback paths passed. |
| M06–M07 | Folded the reference prompt and acoustic style. The corrected Mambo W8 text encoder produced identical audio in ten of eleven matched tests. The multi-segment passage changed and ASR edits increased, so the installer retains the conservative weights. Earlier formant activation PTQ, per-row AR INT8 and all-layer text INT4 failed stage gates. |
| M08–M09 | Portable, non-elevated installer, GUI export, loopback API, installer/uninstaller and recovery from a missing device plugin verified on the host. Clean-machine and subjective voice acceptance remain open. |
| M10 | Mambo is the packaged default. Switching to a prepared fallback pack preserves draft and speed. E21–E24 record corrected semantic sampling and native token boundaries, controlled cross-encoder quality tests, and physical execution. Human listening remains open. |
| Long-form follow-up | Disk-backed text/audio, segment completion verification, whole-manuscript GUI and HTTP, resizable native reading studio, and bilingual first-recording guides. E27–E29 cover the 60-second upstream truncation, physical 34-segment test and release acceptance. |

Current artifacts, exact experiments and external gates are recorded in [STATE](../worklog/STATE.md) and [EXPERIMENTS](../worklog/EXPERIMENTS.md).

## M00 — Environment, reuse and feasibility (time-boxed)
- Inspect OS, Core Ultra model, RAM/disk, compiler/toolchain, GPU/NPU drivers and OpenVINO available devices. Record actual versions, not assumed ones. Detect existing repo content before changing it.
- Examine current official GPT-SoVITS and relevant lightweight/native/ONNX implementations; verify repository existence, activity, compatible model variants, licenses and redistribution terms. Investigate authorized Mambo checkpoint/reference sources. Prefer proven code reuse and minimal dependencies.
- Compare a small set of viable native stacks and model paths. Identify exact upstream revision, checkpoints, frontend resources and reference implementation. Record why each alternative is rejected. Establish formatting, build conventions, reproducibility and ignore rules.
- Run small real device probes and attempt at least one representative subgraph on NPU as early as possible (e.g. text encoder). Do not spend the entire project researching. If model permission or device access is blocked, use a lawful fallback/test fixture and continue.
- Exit: `worklog/DECISIONS.md` contains chosen initial route, evidence, major unknowns, host capability and risks; baseline plan and build scaffold exist.

## M01 — Reference baseline and conversion
- Run pinned upstream/reference inference with authorized inputs, collect waveforms and component timing. Record dependency/model footprint and quality metrics using `BENCHMARK.md`.
- Trace real graph/data flow for selected GPT-SoVITS variant: frontend, language features, reference conditioning, semantic generation, vocoder/decoder, optional extra components. Record tensor shapes/dtypes, stochastic operations, lengths and device-sensitive ops.
- Build reproducible export/conversion script; compare exported component outputs and end-to-end audio against reference. Use an early native inference spike instead of relying on export success.
- Exit: baseline artifacts, manifest/hashes, corpus, timing, and at least one verified native component. Failures have repros.

## M02 — Minimal native end-to-end core
- Implement text frontend with required language resources (start Chinese, mixed digits/punctuation where supported); do not replace neural features with simplistic approximations without comparison.
- Integrate exported/native models, semantic sampling, stopping conditions, conditioning and waveform generation. Reuse appropriate existing implementations when legally and technically sound.
- Implement text-to-WAV CLI as a test/debug harness; run on best available reliable device (CPU baseline preferred for comparison, GPU where needed). No runtime Python required.
- Handle empty/overlong/malformed input, missing assets, deterministic test mode, cancellation and cleanup. Run representative short and long text corpus.
- Exit: verified end-to-end local native synthesis and reproducible build. If Mambo rights/access are blocked, mark voice limitation.

## M03 — Early product vertical slice
- Implement minimal GUI and HTTP contract from `HTTP.md` over a single engine. Ensure UI never freezes, supports cancel and basic playback/export. Use system styles, keyboard navigation, DPI handling and sensible error messages.
- Default single request in flight or bounded queue; don't introduce distributed scheduling. Use localhost-only service and safe input bounds.
- Assemble an early portable build containing all necessary runtime dependencies and model resources available for redistribution. Test from a clean directory with no developer environment on PATH; document setup.
- Exit: runnable early candidate, GUI and HTTP smoke tests, known hardware limitations. Keep this candidate usable during later experiments.

## M04 — GPU and NPU compatibility
- Inventory operations/shapes by stage. Compile and actually execute candidate components on GPU and NPU; inspect outputs and profiling. Record unsupported ops and shape restrictions for the exact runtime and driver.
- Try targeted graph rewrites, shape bucketing, correct masking/padding, fixed-shape alternatives, precision settings and supported state/KV-cache approaches. Test parity for short, long and boundary lengths.
- Prefer minimum viable heterogeneous assignment using a meaningful NPU stage plus GPU stage before attempting advanced decoder optimization. No CPU fallback disguised as NPU.
- Exit: evidence table of supported stage/device combinations, at least one functioning route if target hardware supports it, and precise remaining failures.

## M05 — Heterogeneous pipeline
- Implement explicit device placement, efficient transfers and reusable buffers; expose actual selected stages and fallback reason in diagnostics. Compare CPU, GPU+CPU, NPU+CPU (where viable) and GPU+NPU+CPU configurations.
- Investigate semantic decode placement, prefill/decode split and long-text chunk pipelining only when supported by metrics; distinguish sequential heterogeneous execution from real overlapping execution. Avoid excessive device transfers.
- Verify correctness with actual physical NPU and GPU on representative requests, measure actual device execution plus latency, memory, and energy if reliable instrumentation exists. Verify fallback/recovery when a device is absent or fails.
- Exit: real heterogeneous path demonstrated or hardware/compatibility blocker with executable reproduction; retain best-performing default and explain it.

## M06 — Fixed-voice specialization and packaging reduction
- Profile all required artifacts; determine which reference-conditioning calculations can be precomputed. Compare cached and full paths using real audio. Preserve prompt text and voice profile provenance/version compatibility. Remove HuBERT or other reference-only components from the shipped path only if proven unnecessary.
- Remove unused languages/assets/development tools and unnecessary runtime plugins without breaking CPU fallback, device detection or expected text behavior. Keep build-time conversion separate. Inspect actual package dependency graph.
- Establish a minimal voice profile format only as needed (no generic plugin system). Track installed, download and first-run cache size separately.
- Exit: a measured smaller working package and tests that protect the specialized path.

## M07 — Model quantization (open-ended but evidence-driven)
- Read `BENCHMARK.md`. Start with per-component sensitivity analysis and supported native precisions. Compare baseline FP32/FP16/BF16 as applicable, INT8 and INT4 weight-only, activation PTQ and mixed-precision schemes where genuinely supported. Explore group size, symmetric/asymmetric schemes and selective high precision only when supported and beneficial.
- Use representative Chinese calibration data with appropriate rights, disjoint holdout corpus; preserve conversion scripts, calibration metadata and actual packed artifact hashes. Investigate quantization of embeddings, text encoder, semantic decoder and acoustic decoder independently. Avoid assuming a format implies integer execution or that every stage can be quantized.
- Compare dequantization overhead, device placement/fallback, compiled cache size, memory, time, voice similarity, pronunciation, prosody and artifacts. Test generated sequence behavior, not merely layer tensor error. Retain Pareto-optimal variants; reject unacceptable quality regression or runtime incompatibility.
- Try promising combinations and measure the full deployed package. Explore further weight compression or distillation only if it preserves GPT-SoVITS compatibility, does not require large training runs, has lawful data and is clearly worthwhile. No cloud compute or paid resource without authorization.
- Exit: reproducible accepted/rejected experiment matrix, best validated artifact and conservative fallback. Can repeat after other milestones.

## M08 — Installation and final product polish
- Choose lightweight installer tooling based on clean-machine behavior; deliver portable zip and installer where practical. Bundle permitted DLLs/resources, preserve licenses, ensure executable loading doesn't depend on dev PATH. No driver installation or elevation by default. If drivers are prerequisites, detect and give clear guidance.
- Validate startup, GPU/NPU detection, offline generation, export, playback, uninstall/upgrade as applicable, paths with spaces/non-ASCII, no admin requirement, GUI scaling and cancellation. Respect existing user files and settings.
- Verify HTTP contract from independent process and SDK sample if relevant. Add safe concurrency, error mapping, request limits and loopback behavior tests. Keep documentation concise.
- Exit: release candidate with installation and functional evidence, artifact manifest and third-party notices. Label untested clean-machine conditions.

## M09 — Hardening and targeted optimization loop
- Expand corpus and adversarial cases: Chinese punctuation, numerals, mixed Latin, whitespace, multibyte text, many repeated requests, long documents, interruption, missing/corrupt model, unavailable device, concurrent UI/API. Avoid claiming unsupported language quality.
- Profile bottlenecks, memory leaks and UI responsiveness. Review safety, build reproducibility, numerical correctness and dependency size. Improve high-value items using a measured experiment loop; preserve stable candidate.
- Maintain `worklog/STATE.md` ranked backlog. Each loop: hypothesis -> minimal experiment -> measure against prior best -> accept/reject -> checkpoint. Revisit M04–M07 when there is a new evidence-backed optimization lead. Do not run repeated benchmarks without purpose.
- Exit: best tested release, comparison report, reproducible commands, known issues and prioritized future work. Stop expanding when material improvements require user decisions, hardware or unacceptable cost.

## M10 — Optional additional voices
- Only after core GUI/API/install, voice quality, footprint and hardware objectives have credible results; do not prioritize over unresolved high-value core work. Investigate authorized precomputed voice profiles/checkpoints and then arbitrary reference audio if compatible with the selected version.
- Prefer separate opt-in resources for generic reference encoders so fixed-voice distribution remains small. No training platform. Verify import validation, licensing and isolation; do not accept arbitrary unsafe pickle checkpoints in the production app.
- Exit: tested optional path, or a clear reason to defer it. Keep base install unchanged where possible.
