# Experiment log

## E01 — Windows host, 2026-12-02

Windows 11 22631, Core Ultra 5 125H, Intel Arc 32.0.101.9175 and AI Boost 32.0.100.5540. Physical RAM visible 33150328 KiB, initial D: free 183835262976 bytes. MSVC tools 14.44.35207, CMake 4.4.4, Python 3.12.10, OpenVINO 2026.3.1 build 22476. Inventory with Get-CimInstance Win32_Processor, Win32_OperatingSystem and Win32_PnPSignedDriver. OpenVINO Core.available_devices returned CPU, GPU and NPU.

## E02 — Native GPT-SoVITS v2 and real encoder execution

Pinned generic v2 base, model download hashes in tools/fetch_models.py. Development reference is an original Mandarin sentence synthesized by the eSpeak NG formant engine. No recorded actor or character reference. Five-second prompt in .cache/v2-export/prompt.wav. Download models then run .venv/Scripts/python tools/prepare_voice.py. Pinned upstream revisions in DECISIONS.md. Output baseline pack 1,047,919,447 bytes, 16 files. Model manifest in artifacts/formant/manifest.json. No remote inference.

FAIL as supplied: published RoBERTa returns float16 phone features and takes repeats. Native SDK expects float32 token features with host expansion. tools/bert.py taps the original token tensor after CLS/SEP removal. PASS: .venv/Scripts/python tools/probe_bert.py NPU GPU compared all 24×1024 expanded values bit-exactly against original ORT graph. On a 64-token masked bucket relative L2 error was 0.002240 on NPU, 0.002415 on GPU. Compile/first request 22.81/0.361 seconds on NPU and 6.36/0.027 on GPU under concurrent CPU testing. Actual execution devices NPU and GPU.0. These are individual stage tests.

PASS native CPU DLL: genie_engine_create("artifacts/formant"), genie_engine_synthesize_wav with language 1 and text 重庆的银行今天几点开门？. artifacts/first.wav mono PCM16 32 kHz, 3.04 s, range -26372..26035. Sampling inside graph. Human pronunciation/similarity and PyTorch reference parity NOT RUN. Competing downloads initially invalidated a partial BERT file. Hash check stopped conversion, single retry returned the correct publisher hash.

## E03 — Win32 / HTTP / physical heterogeneous synthesis

Built EasyManbo.exe with CMake, Visual Studio 2022 and the pinned C++ engine source. The upstream Windows SDK static libraries are debug CRT and failed to link in Release (LNK2038). Rebuilt from source without kairo, retained real ORT CPU inference. MSVC rejected oversized source literals in the generated pinyin table. tools/pinyin_table.py re-encodes the same UTF-8 bytes at build time.

PASS independent CPU CLI generated artifacts/appcpu.wav. PASS launch from dist/本地 测试 with --serve --port 19880 --intel. One HTTP request advanced NPU RoBERTa from 1 to 2 and GPU semantic encoder from 0 to 1, with no fallback. Initial NPU count is reference conditioning. Devices execute sequentially. CPU runs AR and waveform synthesis. On the stated host, python tools/check_http.py --port 19880 --out artifacts/hetero-baseline passed four GETs, 13 negative cases, three real WAVs and contention (200 and 429). Warm 3.04/2.68/5.92 seconds of speech took 3.25/2.86/5.30 seconds. Results in artifacts/hetero-baseline/report.json. One run per sentence.

## E04 — Exact fixed conditioning

cmake --build build --config Release --target FreezeVoice then .venv/Scripts/python tools/fix_voice.py. The exact resampled and padded native reference is passed through the pinned CPU HuBERT. Output 1×768×267. Fixed graph returns the identical 205,056 float32 values on the same waveform. Graph 820,415 bytes replaces graph plus weights of 188,979,373 bytes. Source baseline preserved. Modified reference audio requires regeneration.

## E05 — Physical stage gates

Default Intel GPU precision changed discrete prompt tokens against the CPU session. Requesting explicit FP32 for the semantic encoder restored exact tokens on three Mandarin utterances. StageGate on artifacts/formant-fixed compared the same inputs in both sessions. Continuous relative L2 was about 2.05e-7 for the GPU encoder and 0.0017–0.00193 for NPU text features. Four NPU and three GPU executions include one NPU reference pass. See artifacts/stage-gate-f32.log. Build target StageGate with the distribution DLL directory on PATH.

## E06 — Fixed portable acceptance

Run .venv/Scripts/python tools/run_candidate.py dist/EasyManbo-Fixed artifacts/fixed-accept and repeat on dist/EasyManbo-W8 with a fresh output folder. Both passed four GETs, thirteen HTTP error cases, shared-engine contention and synthesis of ordinary, numeric, mixed Latin and very short Chinese. Each exercised 9 NPU and 7 GPU inference calls, zero fallback. System32-only PATH. Fresh process readiness fixed/W8 30.74/24.07 seconds and peak working set 4,119,150,592/2,721,931,264 bytes. Conservative warm RTF 1.24, 0.96, 0.91, one measurement per phrase. No changes inside installed tree. Driver-managed cache delta unknown. tools/check_gui.py dist/EasyManbo-Fixed/EasyManbo.exe --out artifacts/gui-cpu.wav passed generation, cancellation, WAV export via native dialog, playback command and simultaneous HTTP. Audible playback and human review pending.

## E07 — Weight compression

tools/quantize_bert.py produced 300,464,232 bytes vs 598,973,843 for the baseline text encoder. Four disjoint holdouts met the frozen .025 relative L2 and .999 cosine gates. tools/quantize_int4.py produced 169,393,740 bytes but relative L2 was .124–.150. Reject INT4. Hashes and per-text scores in artifacts/quant/*.json. Complete staged fixed/W8 bytes 955,079,041/656,569,430 before final notice refresh. Both had seven raw ASR edits in 38 characters across three sentences (four edits reflect Chinese/Arabic numeral formatting). Use tools/asr.py on recorded WAV folders. Separate W8 candidate until human A/B. The generated sequence is stochastic.
