# Architecture

## Desktop and shared core

[Native Win32](../src/main.cpp) and [Studio](../studio/src/main.rs) are alternative Windows entry points in one distribution. Studio uses Rust, Tauri and a bundled HTML/CSS/JS interface in Windows WebView2. Both call [ManbolizeCore.dll](../src/core.h). Each running app has its own core and loaded voice. Its optional [HTTP listener](HTTP.md) binds exclusively to loopback and shares the same synthesis slot as its GUI. The native executable also provides headless serving.

Studio retains the internal identifier `local.easymanbo.studio` so existing WebView2 profiles stay in use. Both applications resolve the bundled `files.json` beside their executable, and both can open an existing compatible voice pack through its own `files.json`. The core DLL retains its existing `em_*` exports.

The C ABI uses an opaque handle, caller-owned buffers and UTF-8 inputs. The caller quiesces concurrent calls before destruction. Load, generate, export and HTTP changes enqueue work. Status separates completed segments, available audio frames and playback position. Position and waveform stride use 32 kHz mono frames. A take ID and stride identify a waveform envelope. The core rejects stale cursors. The handle joins its workers and releases audio, HTTP and scratch resources on shutdown.

## Text, inference and audio

1. The CMake build integrates pinned Genie v0.5.0 sources with local generators for v2 text rules, scheduler limits and semantic decoding. It normalizes Chinese text on the CPU and prepares phoneme and character alignments.
2. The installed fixed GPT-SoVITS v2 voice carries reference features, prompt codes, and acoustic style derived offline. Every request encodes target text and runs semantic generation and acoustic synthesis.
3. Intel mode attempts OpenVINO RoBERTa on NPU and the semantic encoder on Arc GPU with explicit FP32 precision. ONNX Runtime runs semantic prefill, autoregression and VITS on CPU. The stages execute sequentially. A missing accelerator can fall back independently. The actual completed stage counters and fallback are available through `/devices`. The CPU route executes neither accelerator stage.
4. The shared core appends completed segments to disk-backed 32 kHz mono PCM. Sonic applies pitch-preserving tempo when speed differs from 1×. A bounded waveOut transport plays committed frames during synthesis and reports device position. The envelope stores bounded min/max pairs and coarsens as the recording grows. Cancellation discards the partial take and restores the preceding completed recording.
5. GUI exports and HTTP results use the same recording code, with RIFF WAV or RF64 depending on size. HTTP returns the completed file. Long manuscript upload and audio are spooled to disk. Available storage constrains practical length.

The shipped files sit next to the executables. Startup resolves paths from the executable directory and checks model integrity against the staged inventory. The same package can launch from a different working directory. A prepared data-only voice may be opened for the current session. See [model preparation](MAMBO.md) and [build and packaging](BUILD.md).
