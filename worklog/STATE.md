# Current state

Release candidate: dist/EasyManbo-Setup.exe and dist/EasyManbo.zip. Canonical fixed GPT-SoVITS v2 fallback, Win32 GUI, same-process loopback API, per-user installer, optional local fixed-profile picker. E15 records hashes and setup evidence. No external publish. The older Preview and v2 candidate snapshots are preserved.

PASS on the physical Core Ultra 5 125H: GUI generation/cancel/play command/export, HTTP speech and validation, shared engine, Intel GPU/NPU counters, upstream stage parity, repeated CPU/GPU/NPU routes and one-device fallback, Unicode install/picker paths, uninstall retaining user data. E12–E15 link the raw measurements. Compact portable ZIP (472,576,270 bytes) remains optional because one holdout sentence transcribed worse. Listening kit: artifacts/listening-v2-compact/听评.md.

External acceptance still required:
1. A rightsholder-approved Mambo checkpoint/recording source, permitted conversion/use/redistribution scope and matching transcript. The local pack selection route is tested with the fallback only.
2. Blind human listening for pronunciation, timbre and prosody. Three-sentence ASR and speaker embeddings do not resolve this.
3. Independent offline standard-user install on clean Windows with target drivers, driver cache deltas and audible playback. The host has no accessible clean VM. Energy measurement is pending instrumentation.

Resume by reconciling git status, dist and artifacts with E15. Reproduce with docs/BUILD.md and docs/HTTP.md. The next valuable experiment is to run the same gates on a newly authorized voice or an independent machine. No persistent service or background run is required.
