# 008 Studio workspaces and incremental synthesis

Status: Completed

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
- Visual review fixed page-level overflow from the timeline, kept the document and clip list separately scrollable, and clarified update placeholders. A measured 1.58 s JSON reopen for a 7,200-segment fixture identified unbuffered reads. Buffering reduced the same reopen check to 10.95 ms.
- The native API work is in `211d800`. The workspace and application implementation is in `e39442b`. Validation refinements and the current screenshot complete the milestone.

## Validation and results

| Check | Evidence |
| --- | --- |
| Native segmentation and persistence | PASS. Six locked Studio tests cover supplementary Unicode, punctuation, the soft-break length limit, duplicate occurrences, reorder, split and merge, input restoration, bounded take retention, interrupted metadata writes, multiple instances, and an unsupported schema. Ran `cargo test --manifest-path studio/Cargo.toml --release --locked -- --nocapture` with the staged DLLs on PATH. |
| Studio desktop and editing | PASS. `tests.integration.check_workspaces --screenshots` drove the staged Windows executable and real WebView2 engine. Verified workspace creation, switching, renaming, confirmation and deletion, active restoration, Chinese composition through WebView2 IME events, cross-unit selection, browser Undo/Redo, and an editable 108,900-code-unit paste. Inspected compact, expanded and collapsed layouts. |
| Studio file dialogs | PASS. The Windows picker imported a UTF-8 BOM manuscript with CRLF and a Chinese filename into the editable workspace. The save picker exported 3.83 s of unclipped Mandarin to a Unicode WAV path. |
| Incremental generation and cancellation | PASS. Four Mandarin units rendered on physical Intel with 5 NPU and 4 GPU calls and no fallback. Re-running generation did zero work. Changing one unit reused three, and restoring the text recovered its previous take. Selected and full regeneration, editing during a job, switching during a job, repeated cancellation, and shutdown during inference preserved completed assets and correct input association. |
| Takes, playback and export | PASS. The live suite auditioned and selected alternatives, played and paused during generation, stopped at a missing segment, and kept playing during cancellation. Standard and mixed-version exports matched the selected WAV PCM and every 4,800-frame separator exactly. Restart restored selected takes, isolated damaged metadata and a corrupt WAV, and regenerated the missing take beside a historical take. |
| Seeded baseline | PASS. The 007 cold-verified HTTP engine and Studio workspace export each produced 10.93 s of unclipped speech for the four-segment test at 1× with seed 4177 and identical WAV SHA-256 `872f48605e092ed7af72b0ebc62504e23534f521dc46dbff02f2e44cc877d926`. Both made 5 NPU and 4 GPU calls. The seeded graph variants and paired WAVs are in ignored `scratch/workspaces-paired`. This comparison covers the shared unit boundaries used by the sample. |
| Classic and HTTP | PASS. The Win32 test played and exported real Mandarin and exercised cancellation and concurrent HTTP. CPU HTTP recorded 9 CPU-only requests. Intel HTTP recorded 11 NPU and 9 GPU calls with no fallback. The shared ABI streaming test, long-upload disconnect and spool recovery, 40,000-task scheduler, and RIFF/RF64 probes passed. |
| Build and release | PASS. MSVC Release, locked Cargo Release, six workspace and nine release tests, Ruff, JavaScript syntax, Cargo formatting and Git whitespace passed. A fresh local CalVer build from `e39442b` used the verified prepared voice. Setup matched the portable inventory in a Unicode path and synthesized on CPU. The v00-to-v01 program-only update preserved the earlier voice inventory, and complete voice replacement and uninstall preserved 13 external workspace files byte for byte. |

### Measurements

The baseline is the retained 007 cold-verified Studio package. Generation figures are single unseeded trials, and the final workspace run overlapped installer validation. The baseline device-position timestamp and the Studio Web Audio clock use different measurement points.

| Measurement | Baseline | Studio workspaces |
| --- | ---: | ---: |
| Raw bundled frontend source | 22,984 B | 57,014 B |
| Studio executable | 5,968,384 B | 6,445,568 B |
| Staged installed payload | 952,757,064 B | 953,232,323 B |
| CalVer portable ZIP | 813,562,096 B | 813,736,181 B |
| Fresh process to ready, paired picker runs | 21.26 s | 21.37 s |
| Four-segment synthesis | 9.98 s | 11.08–12.44 s |
| First playable PCM or committed segment | 2.38 s | 2.25–3.19 s |
| First advancing device position or Web Audio clock | 2.68 s | 2.41–3.35 s |
| Main process peak working set | 4.096 GB | 4.096 GB |
| Sampled WebView process RSS | 463 MB | 478 MB |

No frontend runtime packages were added. Rust directly uses the already locked `serde_json` and `uuid` crates. One local regeneration took 2.04 s. The 108,900-code-unit paste reached authoritative segmentation in 0.379 s. For the 100,800-code-unit, 7,200-segment storage fixture, the native pass took 2.85 ms, reconciliation 2.17 ms, the metadata commit 7.99 ms and reopen 10.95 ms. The cached four-clip canvas issued draw commands in 0.296 ms per frame. The final run restored an active workspace in 0.101 s from WebView connection and cancelled an active render in 0.336 s. Active close took 0.399 s in the final run and 10.42 s in an earlier run.

### Visual evidence and artifact review

The [README screenshot](../studio.png) shows Studio playing a committed segment during generation. The local [validation directory](../../artifacts/studio-workspaces-validation) includes empty, pasted, segmented, generating, playing, completed, edited, cancelled, take-selection, long, compact and collapsed states, along with hashes and timing reports.

Reviewed all 294 top-level artifact entries, including prior model candidates, installations, seeded captures, packaging assets and user-owned inputs. Preserved the prepared profiles, rollback packages and historical evidence. A rebrand WebView2 test profile contained only reproducible browser state and had no running owner or reparse points. Its 178 files accounted for 9,479,841 bytes. The tree went from 11,163,550,756 to 11,154,070,915 bytes before adding the new validation evidence. Post-cleanup checks rehashed all 58 files in the retained rebrand rollback and ran the Studio, Classic, HTTP and installer checks from fresh staging paths.

### Remaining validation

The workspace tests exercised the WebView2 composition interface. Physical Microsoft Pinyin entry and blinded listening at non-default tempo remain unverified. Classic and HTTP use continuous Sonic processing. Studio applies tempo per segment, so the byte-equivalence result is scoped to the tested 1× passage. Independent clean-host installation remains open from the release milestone.
