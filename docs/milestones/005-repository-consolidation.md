# 005 Repository consolidation

Status: Completed

## Objective

Make the Windows TTS repository and its development workflows discoverable from the current checkout. Preserve the verified application, release inputs, contributor work and Git history.

## Acceptance

- Document the product, current implementation, build, validation, release and performance in one place per topic.
- Map the original M00–M10 and R00–R07 records into append-only milestones and retire the startup prompt, roadmaps and global worklogs.
- Organize tools by responsibility, preserving regression coverage and packaging inputs. Verify commands against a fresh local stage.
- Review every local artifact group. Delete only identified obsolete generated material after saving relevant results and keeping the current package, rollback and irreplaceable inputs.
- Compare the baseline with post-cleanup builds, synthesis, GUI, HTTP, accelerator, packaging and tool checks. Record limitations and commit locally.

## Implementation

Audited the clean worktree at `d2ff00a`, including build and test entry points, staged runtime discovery, dynamic model paths, tracked inputs and ignored artifact lifecycles. No Git blob at or above 1 MB was found. The host was Windows 11 on Core Ultra 5 125H with 32 GiB RAM, Intel Arc driver 32.0.101.9175 and Intel AI Boost driver 32.0.100.5540.

The current guides and four historical milestones replace the startup prompt, global worklogs and phase-specific roadmaps. Use `git show d2ff00a:worklog/EXPERIMENTS.md` for the original records. The product layout remains native in `src/` and Tauri in `studio/`. Moved the native probes, package integration tests and hardware checks to `tests/`. Grouped route, fidelity and timing commands in `benchmarks/`, and build, model, packaging and diagnostic commands under `tools/`. CMake still builds the existing named targets. Added explicit coverage for HTTP client disconnect and spool cleanup by promoting the prior one-off reproduction.

## Artifact review

The complete artifact tree was classified from local paths, manifests, active script defaults and Git history. An explicit preview at `scratch/consolidation/cleanup-preview.json` captured 445 file identities across 34 targets. The scratch-only review tool rejected reparse points and compared file sizes, modification times, file IDs and hardlink counts just before deletion.

The tree decreased from 30,938,508,824 to 8,374,290,551 logical bytes. It lost 22,564,218,273 logical bytes and D: free space increased by 22,564,667,392 bytes during the deletion window. The direct measurements precede new tests. Pre- and post-cleanup SHA-256 verification passed for the current and E30 installers and ZIPs, every file in both staged manifests, five retained voice graphs and the original Mambo inputs.

- Retired the superseded E19, E23, E26 and pre-E30 manuscript distributions, the original formant installer and the LZMA trial. E30 remains the rollback and seeded-audio comparison point. The trial measurements and recipe are in [002](002-fixed-voice-and-packaging.md).
- Removed rejected formant INT4, activation QDQ and per-row AR outputs and intermediate formant stages. Retained formant-fixed for original calibration, formant-v2 for the conservative fallback and the data-only Compact pack for profile compatibility and group-32 decoder comparison. Preserved per-candidate JSON, oracle data and listening samples.
- Reversed the prior retention of the uncorrected Mambo W8 ZIP and redundant conversion stages. The corrected W8 ZIP preserves the paired comparison. Its text encoder is identical by SHA-256 to the retained formant W8 graph, so the second raw copy was removed. Retained Mambo fixed-stage inputs, the aligned acoustic pack used by the sampler, the shipped prepared voice and the independent oracle and captures for resuming conversion.
- Removed temporary inspection helpers, older profiling dumps and the superseded disconnect reproduction. The maintained regression now exercises that behavior. Kept the current distribution in `dist/`, original checkpoints and recording in `.cache/mambo/`, and useful route, seed and listening evidence in `artifacts/`.

The new stage, installer and ZIP were generated in scratch. The baseline and rebuilt stage have the same 58-file inventory and identical voice and third-party runtime files. Only the two rebuilt native binaries and the HTTP guide changed bytes. Hardware StageGate and independent-reference comparisons passed on the retained model.

## Verification

Evidence for this milestone is under `scratch/consolidation/`. Run the [build and package commands](../BUILD.md) against a new stage, followed by the documented checks. The pre-change checks were run against the promoted release using the corresponding pre-move paths.

| Check | Baseline | After consolidation and cleanup |
| --- | --- | --- |
| MSVC native and locked Tauri builds | PASS | PASS. All four relocated CMake generators reproduced their current generated sources byte for byte. |
| Scheduler and recording probes | PASS | PASS. The 40,000-task scheduler and RIFF/RF64 boundary checks ran without requiring a voice. |
| Classic and Studio portable workflows | PASS | PASS. Export, cancellation, playback, FFI stream control, profile switching and the Windows render endpoint were exercised. |
| Packaging and installer | Existing stage and release hashes verified | PASS. Generated setup (811,649,436 bytes) and ZIP (813,501,989 bytes). Installed from a Unicode path with spaces, checked all 58 files, launched both interfaces, refused an occupied destination and preserved the exported WAV on uninstall. |
| Mambo fidelity and tools | Prior E34 baseline available | PASS. Seed 4177 five-file holdout matched the promoted WAVs byte for byte. Rebuilt all 15 reference pack files from the retained acoustic input with the relocated sampler and matched them byte for byte. Quantizer, reference parity, pitch/tempo, device profiler and encoder diagnostic also executed. |
| CPU and Intel HTTP | PASS | PASS. Both runs passed 15 invalid requests, contention, synthesis, tempo endpoints and clean-PATH model discovery. CPU remained at zero accelerator calls. Intel recorded 11 NPU and 9 GPU calls with no fallback. The disconnect regression freed both spools and immediately recovered the synthesis slot. |
| Four-route benchmark smoke | Prior E36 result available | PASS. CPU 0/0, Intel 8/7, GPU+CPU 0/7 and NPU+CPU 8/0 physical NPU/GPU calls. Both omitted-plugin routes reported the expected fallback. Used one repeat per short sample, plus the multi-segment sample, to verify the entry point. |
| Long HTTP manuscript | Prior E34 result available | PASS. The 605-character case returned 117.43 s of PCM and advanced each physical accelerator by 34 without fallback. Large chunked text, oversized JSON and invalid UTF-8 checks passed. |

Ruff lint and format checks, Cargo formatting, JavaScript syntax, Markdown links, documented module paths and Git whitespace checks (with existing CRLF accepted) passed. The optional WASAPI probe initially lacked its dependency on the interpreter path. It passed with the existing pinned PyAudioWPatch cache and matched the 48 kHz endpoint signal to the exported WAV.

The test-only staged package, installer, ZIP, exported data-only voice, regenerated profile and duplicate W8 model were removed from scratch after validation (4,592,306,573 logical bytes). Test reports, the candidate manifest and archive digests remain there. The promoted distribution and E30 rollback were used for recovery throughout.

## Remaining validation

Independent clean-host installation and blinded human listening remain open. The model checks reused verified local source assets and the independent reference captures. A clean download-to-export run and the full historical quantization matrix were outside this consolidation. Public redistribution rights remain subject to the [voice record](../voices/mambo.txt).
