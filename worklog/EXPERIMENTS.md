# Experiment log

## E01 — Windows host, 2026-12-02

Windows 11 22631, Core Ultra 5 125H, Intel Arc 32.0.101.9175 and AI Boost 32.0.100.5540. Physical RAM visible 33150328 KiB, initial D: free 183835262976 bytes. MSVC tools 14.44.35207, CMake 4.4.4, Python 3.12.10, OpenVINO 2026.3.1 build 22476. Inventory with Get-CimInstance Win32_Processor, Win32_OperatingSystem and Win32_PnPSignedDriver. OpenVINO Core.available_devices returned CPU, GPU and NPU.

## E02 — Native GPT-SoVITS v2 and real encoder execution

Pinned generic v2 base, model download hashes in tools/fetch_models.py. Development reference is an original Mandarin sentence synthesized by the eSpeak NG formant engine. No recorded actor or character reference. Five-second prompt in .cache/v2-export/prompt.wav. Download models then run .venv/Scripts/python tools/prepare_voice.py. Pinned upstream revisions in DECISIONS.md. Output baseline pack 1,047,919,447 bytes, 16 files. Model manifest in artifacts/formant/manifest.json. No remote inference.

FAIL as supplied: published RoBERTa returns float16 phone features and takes repeats. Native SDK expects float32 token features with host expansion. tools/bert.py taps the original token tensor after CLS/SEP removal. PASS: .venv/Scripts/python tools/probe_bert.py NPU GPU compared all 24×1024 expanded values bit-exactly against original ORT graph. On a 64-token masked bucket relative L2 error was 0.002240 on NPU, 0.002415 on GPU. Compile/first request 22.81/0.361 seconds on NPU and 6.36/0.027 on GPU under concurrent CPU testing. Actual execution devices NPU and GPU.0. These are individual stage tests.

PASS native CPU DLL: genie_engine_create("artifacts/formant"), genie_engine_synthesize_wav with language 1 and text 重庆的银行今天几点开门？. artifacts/first.wav mono PCM16 32 kHz, 3.04 s, range -26372..26035. Sampling inside graph. Human pronunciation/similarity and PyTorch reference parity NOT RUN. Competing downloads initially invalidated a partial BERT file. Hash check stopped conversion, single retry returned the correct publisher hash.
