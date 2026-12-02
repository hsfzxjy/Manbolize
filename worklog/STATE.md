# Current state

M02/M03/M05 development build runs on this host. Original native CPU v2 baseline in artifacts/formant. Win32 app and loopback HTTP share one loaded engine. Verified HTTP synthesis with explicit physical NPU RoBERTa and GPU semantic encoder, CPU autoregression and VITS. First portable staging at dist/本地 测试 (development snapshot), HTTP evidence in artifacts/hetero-baseline. No Mambo clearance. Voice is a synthetic reference.

Last experiment E04: native HuBERT output frozen bit-exactly; artifacts/formant-fixed is 188,158,958 bytes smaller than baseline. Next verify fixed package end-to-end, inspect GUI export, compare ASR on test corpus and quantize BERT separately. Verify package notice coverage, clean PATH and immutable model data. Native artifacts and caches inside repo. True clean Windows and human listening pending.

Recovery: read EXPERIMENTS and DECISIONS, check git status, dist, artifacts and the PID in artifacts/server.pid before starting another instance. The temporary development listener is loopback port 19880. Only stop a matching executable launched for this test. ASR development model downloading under .cache/asr. Reproduction scripts in tools/. No release published.
