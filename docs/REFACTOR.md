# Dual-interface refactoring roadmap

The verified E30 package in `dist/` is the comparison point. Stage candidates under `artifacts/` until they pass release checks. The Core Ultra 5 125H host has 32 GiB of RAM, Intel Arc 32.0.101.9175, Intel AI Boost 32.0.100.5540, Windows 11 build 22631 and 136 GB of free space on D: at kickoff. MSVC, CMake, Rust x64 and the repository Python environment are available.

## R00 — Establish the E30 baseline

The Win32 executable owns the engine, loopback API, window and waveOut device. Its synthesis code already emits ordered Mandarin segments to an OS-deleted PCM file and reports completed segments. Only the finished recording reaches playback. Sonic carries tempo state across segments. OpenVINO runs RoBERTa on NPU and the semantic encoder in FP32 on Arc. ONNX Runtime handles the semantic decoder and VITS on CPU. E21–E25 document reference and W8 quality results. E27–E30 cover the long-manuscript and current package gates. Capture a fresh four-route benchmark with `tools/benchmark.py`; retain original package hashes, WAVs, timings and memory. E30 cannot start playing before the synthesized WAV is complete.

## R01 — Extract the shared Windows application core

Keep the pinned engine, text frontend, model integrity checks and HTTP implementation. Move the application lifecycle and audio transport into one native DLL with an opaque C handle, caller-owned buffers and no cross-language callbacks. Keep Win32 resource IDs, layout and CLI arguments. Use the GUI process as the ownership boundary. Each process loads its own model if both interfaces are open. Explicit loopback binding gives one service ownership of a port.

Acceptance: packages launch from a different working directory. Win32 and the CLI run the existing regression scripts. [The C header](../src/core.h) defines the FFI contract. The caller supplies UTF-8 strings, owns output buffers and quiesces callers before destroying the opaque handle. `available`, `position` and `stride` use 32 kHz mono frame counts. `(take, stride)` identifies an envelope and `em_waveform` rejects stale cursors. `em_http`, `em_load`, `em_generate` and `em_export` enqueue work. The handle joins its workers and closes the audio device, scratch files and loopback listener on destruction. Each process has one synthesis slot shared by its GUI and HTTP server.

## R02 — Stream the existing segment output

Publish committed PCM after each complete segment, preserve original tempo and silence processing, and read it from a shared bounded waveOut player with hardware-reported position. A separate, bounded waveform envelope records actual output samples. Keep completed segment count, available frames and playback position separate. Stop disarms playback, cancellation also drops the partial recording, and seek is restricted to available frames.

Acceptance: real overlapping generation and device playback, underrun recovery, pause/resume, seek, stop, cancel, retry, close and export. Check seeded WAV equivalence against E30.

## R03–R04 — Build and inspect Studio

Use Tauri 2 with a small local HTML/CSS/JS editor and canvas timeline. Rust uses the C ABI and native file dialogs. IPC carries status and the incremental waveform envelope. Studio supports the prepared voice profile, device route, manuscript mode, transport and local HTTP. Capture the actual normal and compact windows in idle, ready, generating, streaming, completed and cancelled/error states.

## R05 — Package both applications

Stage both executables beside one core DLL and one copy of all voice and runtime files. Reuse the existing NSIS installer and ZIP. Use the Windows 11 system WebView2 runtime, detect its absence and describe the offline prerequisite. Verify setup, portable launches from another working directory, file inventories, port ownership and uninstall. Keep E30 intact until a new package passes.

## R06 — Profile and optimize physical device execution

Capture load, frontend, encoder, decoder and waveform timings, CPU cost versus wall time, memory, time to first playable PCM, first device-reported sample and underruns. Compare the four device routes on matched inputs. Use the profile to select at least two bounded experiments, with a seeded quality comparison and a repeatable latency or memory gate. Keep the conservative Mambo weights until a candidate passes the existing voice-quality gate.

## R07 — Clean up and record release readiness

Inventory `artifacts/` by path, repository references and recoverability. Preserve working packages, source voice assets and benchmark evidence. Remove only verified obsolete build copies or reproducible duplicates. Record paths, bytes, commands and any remaining external validation, including a separate clean Windows machine and human listening.
