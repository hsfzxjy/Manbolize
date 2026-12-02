# Build and reproduce on Windows x64

Run PowerShell in the repository root. The tested host had Visual Studio 2022 Build Tools with C++ and the Windows SDK, CMake 4.4.4 and Python 3.12.10. The installer additionally uses the repo-local NSIS 3.13 compiler. The stage script uses the 14.44.35112 app-local VC redistributable directory listed in its source. Allow about 20 GB for duplicated experiment trees and the independent reference environment.

```powershell
New-Item -ItemType Directory -Force .cache/tmp, artifacts | Out-Null
$env:TEMP="$pwd/.cache/tmp"
$env:TMP=$env:TEMP
$env:PIP_CACHE_DIR="$pwd/.cache/pip"
$env:HF_HOME="$pwd/.cache/hf"
$env:RUFF_CACHE_DIR="$pwd/.cache/ruff"
$env:PYTHONUTF8="1"
py -3.12 -m venv .venv
$py="$pwd/.venv/Scripts/python.exe"
& $py -m pip install numpy==1.26.4 onnx==1.19.1 ml_dtypes==0.5.3 onnxruntime==1.32.0 openvino==2026.3.1 espeakng-loader==0.2.4 torch==2.3.0 psutil
& $py tools/bootstrap.py --installer
& $py tools/fetch_models.py
& $py tools/prepare_voice.py
$ov=& $py -c "import pathlib,openvino;print(pathlib.Path(openvino.__file__).parent)"
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 "-DOPENVINO_ROOT=$ov" "-DPython3_EXECUTABLE=$py"
cmake --build build --config Release --target EasyManbo FreezeVoice StageGate -j 4
& $py tools/fix_voice.py
& $py tools/stage.py --name EasyManbo-Local --voice artifacts/formant-fixed
& $py tools/distribute.py dist/EasyManbo-Local
& $py tools/run_candidate.py dist/EasyManbo-Local artifacts/local-accept
& $py tools/check_install.py dist/EasyManbo-Local-Setup.exe dist/EasyManbo-Local.zip
```

The model fetch scripts pin revisions, sizes or hashes and keep partial downloads under `.cache`. Staging requires a fresh name. The prepared package contains the reference and every file required for inference. The above dependency reconstruction used an existing developer host; a fresh isolated development machine remains a separate verification.

## Stage and quantization experiments

```powershell
$env:PATH="$pwd/dist/EasyManbo-Local;$env:PATH"
build/Release/StageGate.exe artifacts/formant-fixed artifacts/encoder-captures
& $py tools/quantize_encoder.py
& $py tools/quantize_bert.py
& $py tools/quantize_int4.py
& $py tools/stage.py --name EasyManbo-Local-W8 --voice artifacts/formant-fixed --encoder artifacts/quant/roberta-int8.onnx
& $py tools/run_candidate.py dist/EasyManbo-Local-W8 artifacts/local-w8-accept
```

StageGate requires physical Intel GPU and NPU, compares real tensors to ORT CPU, and writes six captures when given a fresh output directory. For each text it checks continuous output error and exact integer prompts. The first three utterances are calibration data. The last three are holdouts. Run `tools/probe_bert.py NPU GPU` for the single-stage masked text encoder comparison.

## Clean-machine acceptance still required

Transfer only the setup executable to a fresh Windows 11 x64 standard-user system with supported Intel drivers. Disconnect networking before launching. Install to an empty path containing spaces and Chinese characters. Generate and export the three sentences in `tools/check_http.py`, enable the loopback endpoint and record the change in device counters reported by `/devices`. Confirm CPU-mode generation on a system without the accelerators. Uninstall with a user export in the installation directory and verify that the WAV survives. Record drivers, cache growth and peak memory. The repo-local round trip and System32-only PATH tests cover this development host.
