# 008 Studio workspaces and incremental synthesis

Status: In Progress

## Objective and scope

Deliver persistent dubbing workspaces, authoritative in-editor segmentation, independent audio takes, incremental synthesis, playback and export in the Tauri Studio. Preserve Classic, the loopback API, the existing packaged voice and ordinary Windows updates.

## Acceptance and plan

- Keep the verified CalVer 007 portable baseline and run the existing Studio check against it. Record app and UI sizes and Mandarin playback timing.
- Establish exact model inputs, align text ranges with engine inputs, and test punctuation, Unicode, duplicate occurrence identity, long scripts and edit locality.
- Validate transactional user-data storage, autosave and restart, damaged or orphaned assets, unsupported fields and mixed-version takes.
- Exercise incremental and explicit regeneration, playback and cancellation independently, immutable snapshots, take selection and export ordering against real Mandarin.
- Inspect the actual WebView2 UI at different window sizes. Check native GUI, streaming, HTTP, clean packaging inputs and upgrade isolation. Review the complete artifacts tree before closing.

## Progress and decisions

- Started at `e902a3edc245ec19a8072424fa5f6b95781ac29e` with only the untracked attachment. The 007 cold-verified portable baseline is retained. Baseline command: `.venv/Scripts/python.exe -m tests.integration.check_studio <cold-verified Studio executable> scratch/workspaces-baseline --screenshots`.
- The pinned Genie splitter measures UTF-8 decoded scalar values, breaks on hard punctuation and line ends, retains adjacent closing quotes and uses a 44-scalar soft-break limit in Manbolize. Classic and HTTP additionally use a streaming UTF-8 reader. Engine chunks follow individual synthesis units. The Chinese frontend, prompt conditioning and autoregressive state are applied per unit. This permits moving and reusing exact inputs, with optional listening review for prosody in new context.
- Use the existing native splitter to report authoritative spans and the exact-unit engine entry to prevent resplitting. Store per-take WAVs outside the install tree. The initial editor approach keeps the native textarea and uses a synchronized, noninteractive decoration layer.
- No voice breakpoint is needed. Studio adds an exact-unit caller of the same prepared models and requires no new voice files or identity.
- Baseline Studio passed with 5 NPU and 4 GPU calls and no fallback. First playable PCM was 2.383 s, first advancing device position 2.680 s and synthesis 9.979 s. The shared scheduler and RIFF/RF64 probes passed after the native ABI extension.
- Studio now commits individual takes and runs the workspace suite in an isolated WebView2 profile. The first fixture paired a dev Studio with the retained CalVer native DLL. Reconfiguring CMake for `dev` corrected the version mismatch. The subsequent run passed Mandarin playback during generation and local reuse. The test then exposed an observation race between consecutive jobs with equal completed counts. Job IDs now distinguish them.
- Next action: run the complete workspace test, seeded PCM comparison and native/HTTP regressions. Rebuild native with `cmake --build build --config Release --target Manbolize -j 4`, build the locked Studio crate and stage using the existing prepared Mambo profile.

## Validation and results

Pending implementation.
