# Product mission

## Product

A small, polished Windows 11 x64 application that turns Chinese text into high-quality local speech using GPT-SoVITS, initially for Mambo-style voice synthesis. A nontechnical creator should be able to install, type or paste text, generate, listen and save audio without setting up a Python environment. The same inference engine is available through a local HTTP endpoint.

Use only authorized voice assets. The ideal fully offline one-step install is conditional on redistribution rights; if rights are unclear, provide a simple import/setup route with explicit explanation, not an illegal bundled model or silent download. Use an authorized fallback voice for engine tests if necessary; this does not complete Mambo-specific acceptance.

## Hard requirements

- Compact **total** delivered and installed footprint, counting model files, runtime, text resources and caches. No hidden required downloads. Make offline behavior explicit.
- Target Intel Core Ultra-class AI PCs with integrated GPU and NPU. Verify the actual generation and driver stack. Implement and demonstrate a real GPU + NPU route for ordinary synthesis on supported hardware, with CPU for suitable tasks. Fallback is important but not proof of heterogeneous success.
- Native-looking responsive desktop GUI: text input, voice selection/status, synthesis, cancellation, progress, playback, export WAV, basic settings and actionable failures. Speed control if correctly supported. MP3 is optional if it does not compromise footprint or delay release.
- Stable documented local HTTP API and shared loaded engine between GUI and API. Default loopback only, explicit service status, bounded resources, no external inference.
- End-user installation must be straightforward; no command-line, environment management or developer tooling required. Prefer a portable distribution plus simple installer if both are economical. Validate a clean Windows environment when accessible; otherwise provide explicit validation procedure and mark untested.
- GPT-SoVITS compatibility, not replacement with unrelated TTS for convenience. Pin one supported model family/version initially; choose based on actual Mambo assets, fidelity, exportability and device support. Do not promise compatibility with every checkpoint or use architecture assumptions from another version.
- Avoid overengineering; prioritize one reliable use case. Optional arbitrary authorized voice import or zero-shot reference conditioning only after core quality, footprint and packaging gates are satisfied.

## Engineering preferences (not hard commitments)

A small native core (e.g. C++ with OpenVINO C++ API) is a strong candidate, with Win32/WTL or another genuinely lightweight Windows-native GUI. Rust or another justified native implementation may win if reuse and measured outcomes are better. Compare actual binaries and deployment dependencies before committing to a stack. Development-only Python conversion and reference scripts are allowed. Consider ONNX/IR as intermediate formats, but retain whichever execution route is best supported and tested.

Explicit per-stage placement is preferred to opaque fallback for proving heterogeneous inference. Explore text frontend on CPU, text encoder/BERT on NPU, autoregressive semantic prefill/decode on NPU/GPU/CPU, and waveform decoder on GPU. These are hypotheses. Fixed-reference preprocessing (e.g. HuBERT features, semantic tokens, spectrogram, prompt embeddings) may be cached/precomputed if verified equivalent for the pinned architecture. Analyze data copies, dynamic shapes, padding semantics, state and KV caches. Pipeline independent text chunks only when order, prosody and cancellation remain correct.

## Optimization contract

Establish a reference-quality and reference-footprint baseline before selecting numerical targets. Minimize complete distribution size on a measured Pareto frontier with quality, latency, device support and reliability. Quantize models actively, not just the code. Keep reproducible conversion recipes and record candidate rejection reasons. Prefer a smaller fixed-voice package to shipping unused generic components, but keep a straightforward path to additional authorized voice profiles if economical.

Aspirational targets such as sub-500 MB installed size or real-time synthesis are useful hypotheses, not promises or pass conditions before measurement. Never mislabel a compressed download as installed footprint or assume quantization is supported by every device.

## Non-goals

Cloud backend, CUDA/NVIDIA-specific optimization, Linux/macOS distribution, video editor, online voice marketplace, multi-track editing, training, elaborate plugin ecosystem, or a broad model-serving framework. No mandatory telemetry, login, network service exposure, or hidden background process.

## Definition of done

A runnable Windows build, reproducible source and packaging instructions, one authorized tested Mambo voice path (or explicit blocker plus tested authorized fallback), a GUI-to-audio and HTTP-to-audio demonstration, actual device and quality evidence, installation validation evidence, footprint/performance report, license/provenance notes and known limitations. A release candidate may precede the final optimization pass; it must be labeled honestly. If actual target hardware or licensed assets are unavailable, deliver the maximum working subset and precise remaining acceptance tests rather than claiming completion.
