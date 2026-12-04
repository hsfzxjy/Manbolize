# Reproduce the Windows x64 release

The tested developer host used Visual Studio 2022 Build Tools with C++ and the Windows SDK, CMake 4.4.4, Rust 1.100.0 (`x86_64-pc-windows-msvc`), Python 3.12.10 and FFmpeg. Cargo uses the checked-in lockfile for Tauri 2.13. Python, Rust and FFmpeg are development tools. Windows supplies Intel GPU/NPU drivers and the Evergreen WebView2 Runtime. The stage script uses the 14.44.35112 app-local Visual C++ redistributable from the build tools. Run PowerShell in the repository root.

## Environment and weights

```powershell
New-Item -ItemType Directory -Force .cache/tmp, artifacts | Out-Null
$env:TEMP="$pwd/.cache/tmp"
$env:TMP=$env:TEMP
$env:PIP_CACHE_DIR="$pwd/.cache/pip"
$env:HF_HOME="$pwd/.cache/hf"
$env:TORCH_HOME="$pwd/.cache/torch"
$env:NUMBA_CACHE_DIR="$pwd/.cache/numba"
$env:RUFF_CACHE_DIR="$pwd/.cache/ruff"
$env:PYTHONUTF8="1"
py -3.12 -m venv .venv
$py="$pwd/.venv/Scripts/python.exe"
& $py -m pip install numpy==1.26.4 onnx==1.19.1 ml_dtypes==0.5.3 onnxruntime==1.32.0 openvino==2026.3.1 espeakng-loader==0.2.4 torch==2.3.0 psutil==5.9.8
& $py -m pip install transformers==4.41.1 librosa==0.10.2.post1 scipy==1.13.1 torchmetrics==1.5.2 einops==0.8.1 cn2an==0.5.23 pypinyin==0.53.0 jieba-fast==0.53 opencc-python-reimplemented==0.1.7
& $py tools/bootstrap.py --installer
& $py tools/reference_data.py
```

The development model downloads are pinned by revision and digest. Interrupted downloads retain partial files. The dependency versions above reconstruct the tested environment. Rebuilding the development environment from zero on an independent Windows installation is pending.

## Reference, hardware and native build

```powershell
$ov=& $py -c "import pathlib,openvino;print(pathlib.Path(openvino.__file__).parent)"
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 "-DOPENVINO_ROOT=$ov" "-DPython3_EXECUTABLE=$py"
cmake --build build --config Release --target EasyManbo FreezeVoice StageGate -j 4
cargo build --manifest-path studio/Cargo.toml --release --locked -j 4
```

For the Mambo product, now follow [Rebuild the Mambo voice](MAMBO.md), then proceed to packaging below. To independently reproduce the historical **formant** comparison instead, run the following development commands.

```powershell
& $py tools/fetch_models.py
& $py tools/prepare_voice.py
& $py tools/fix_voice.py
$env:PATH="$ov/libs;$pwd/build/Release;$env:PATH"
build/Release/StageGate.exe artifacts/formant-fixed artifacts/encoder-captures
& $py tools/reference_v2.py --native-text
& $py tools/reference_v2.py
& $py tools/align_voice.py
& $py tools/fix_acoustic.py
build/Release/StageGate.exe artifacts/formant-v2 artifacts/v2-captures
& $py tools/check_reference.py artifacts/reference artifacts/v2-captures
```

The graph capture checks require physical Intel GPU and NPU. The official reference uses the full g2pW frontend, original FP32 CPU models, the same fixed formant recording, a fixed seed per phrase and FFmpeg 32 kHz resampling. The native-text reference isolates conversion differences using captured native phone IDs and BERT. Each build stage writes a distinct directory. For fresh measurements choose a new path or workspace and retain the prior candidates.

## Package and exercise

```powershell
& $py -m pip install websocket-client==1.8.0 pywin32==306
$candidate = "artifacts/dual-release"
& $py tools/stage.py --name EasyManbo-Mambo --voice artifacts/mambo-reference-voice --output-dir $candidate
& $py tools/distribute.py "$candidate/EasyManbo-Mambo"
& $py tools/run_candidate.py "$candidate/EasyManbo-Mambo" artifacts/dual-api
& $py tools/check_stream.py "$candidate/EasyManbo-Mambo" artifacts/dual-stream
& $py tools/check_studio.py "$candidate/EasyManbo-Mambo/EasyManboStudio.exe" artifacts/dual-studio --screenshots
& $py tools/check_install.py "$candidate/EasyManbo-Mambo-Setup.exe" "$candidate/EasyManbo-Mambo.zip"
& $py tools/benchmark.py "$candidate/EasyManbo-Mambo" artifacts/dual-routes
```

The per-user installer and portable ZIP use the same verified staged inventory. Both executables use a single `EasyManboCore.dll` and voice/runtime tree. Studio uses the installed Windows WebView2 runtime. Setup performs no network installation. The benchmark uses a sanitized PATH and launches one route at a time. The single-device tests omit one plugin using temporary hardlinks. Three repetitions of each short phrase and one longer passage are recorded per route. `tools/stage.py --native-only` stages a development fixture without Studio.

The local `EASYMANBO_PROFILE` environment variable can point to an absolute NDJSON path to record stage timings. Start a fresh directory per run. `tools/profile_routes.py PACKAGE OUTPUT --trials move4 cpu gpu npu` controls the test seed, records process CPU cost and compares identical text across the enabled routes. For the copy, thread and I/O binding experiments, configure the development build with `-DEASYMANBO_EXPERIMENTS=ON`, stage separately and use `--trials copy4 move4 move2 move6 bind4`. Restore `-DEASYMANBO_EXPERIMENTS=OFF` for distribution builds. Optional Windows audio-endpoint validation uses `PyAudioWPatch==0.2.12.9` and `tools/check_loopback.py PACKAGE OUTPUT`.

## Compression and quality

To reproduce the Mambo weight-only encoder comparison without preparing the separate formant voice, use the following commands in the development environment. Each test-only seed writes a fresh local stage and resets all random sessions before every phrase.

```powershell
& $py tools/quantize_bert.py --source artifacts/mambo-reference-voice/models/roberta.onnx --out artifacts/mambo-work/roberta-w8.onnx
& $py tools/stage.py --name EasyManbo-Mambo-W8 --voice artifacts/mambo-reference-voice --encoder artifacts/mambo-work/roberta-w8.onnx
& $py tools/seeded_speech.py dist/EasyManbo-Mambo artifacts/paired-base --repeat-first
& $py tools/seeded_speech.py dist/EasyManbo-Mambo-W8 artifacts/paired-w8
& $py tools/seeded_speech.py dist/EasyManbo-Mambo artifacts/long-base --seeds 4177 --holdout
& $py tools/seeded_speech.py dist/EasyManbo-Mambo-W8 artifacts/long-w8 --seeds 4177 --holdout
```

Compare the WAV SHA-256 values in each seed's `report.json`. Ten of eleven Mambo pairs were identical. The long passage differed and had more ASR edits with W8. The main installer uses the conservative text encoder. The following experiments use the historical formant baseline.

```powershell
& $py tools/quantize_bert.py
& $py tools/quantize_int4.py
& $py tools/quantize_encoder.py
& $py tools/quantize_ar.py
& $py tools/quantize_ar.py --group 32
& $py tools/stage.py --name EasyManbo-Compact --voice artifacts/formant-ar8-g32 --encoder artifacts/quant/roberta-int8.onnx
& $py tools/run_candidate.py dist/EasyManbo-Compact artifacts/compact-accept
& $py tools/distribute.py dist/EasyManbo-Compact --zip-only
& $py -m pip install faster-whisper==1.2.1 speechbrain==1.0.3 torchaudio==2.3.0
& $py tools/qa_assets.py asr speaker
& $py tools/asr.py artifacts/reference
& $py tools/asr.py artifacts/release-accept
& $py tools/asr.py artifacts/compact-accept
& $py tools/speaker_score.py artifacts/reference artifacts/release-accept artifacts/compact-accept
& $py tools/review_audio.py artifacts/release-accept artifacts/compact-accept artifacts/listening
```

The stage gate uses three calibration utterances followed by three disjoint holdouts. AR quantization compares prefill and eight subsequent teacher-forced decode logits per phrase. The recognition score includes differences in written numeral formatting. The speaker probe compares same-text output with the official CPU implementation using 192-dimensional ECAPA embeddings. Human preference and character identity require separate evaluation.

## Verify long manuscripts

From the repository root, use a new output directory or WAV filename for each run. `tools/check_long.py` submits a real 605-character manuscript and checks physical accelerator counters. Its plain-text fixture is larger than the JSON body limit. To exercise a pasted manuscript through the native window, pass a UTF-8 text file to `--paste`. To exercise the Windows file picker, use `--manuscript` instead.

```powershell
& $py tools/check_long.py dist/EasyManbo-Mambo artifacts/long-http-retest
& $py tools/check_gui.py dist/EasyManbo-Mambo/EasyManbo.exe --intel --paste manuscript.txt --out artifacts/long-editor-retest.wav
cmake --build build --config Release --target CheckScheduler CheckRecording
build/Release/CheckScheduler.exe
build/Release/CheckRecording.exe artifacts/recording-retest.wav
```

The native probes exercise 40,000 finished task records and the RIFF/RF64 size boundary. They are development tools and stay outside the distribution.

## Test installation on a fresh machine

Transfer only the setup executable to a fresh Windows 11 x64 standard-user system with supported Intel drivers. Disconnect networking, install to an empty path containing spaces and Chinese characters, and generate and export the three phrases in `tools/check_http.py`. Enable HTTP and record `/devices` before and after a request. Test CPU mode on a machine without accelerators. Leave an exported WAV in the install folder, run its uninstaller and verify the export survives. Record the driver versions, cache growth and peak memory. The current round trips were on the development host.

## Prepare a separately authorized fixed voice

A prepared pack contains `files.json`, `voice/manifest.json`, graph and weight files, the matching fixed reference WAV/transcript and notices. Supported profile IDs are `formant` and `mambo`, model family GPT-SoVITS v2. The Mambo producer must verify the actor or rightsholder's grant for the recording and the checkpoint and include that record under `voice/RIGHTS.txt` before assembling the inventory. SHA-256 checks verify bytes. They do not establish permission. A change to the reference requires regenerating its derived codes, features and acoustic style.

To export the staged Mambo profile without application binaries, run `python tools/export_voice.py dist/EasyManbo-Mambo artifacts/voice-only`. In the application turn off HTTP, choose **更换音色…** and open the pack's `files.json`. Alternatively run `EasyManbo.exe --profile D:\path\to\files.json`. Selection applies to the current session. Opening the installed application's own `files.json` restores its default voice. Only the data directory is used from the chosen pack. Raw training checkpoints need offline conversion before this step.
