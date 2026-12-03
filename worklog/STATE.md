# Current release candidate

All four owner requests are complete locally. `dist/` holds the Mambo per-user installer, portable ZIP and unpacked app. Use the installer or run `dist/EasyManbo-Mambo/EasyManbo.exe`. Build and conversion instructions are in [BUILD.md](../docs/BUILD.md) and [MAMBO.md](../docs/MAMBO.md).

| Deliverable | Verified result |
| --- | --- |
| Mambo integration | Pinned MamboTTS v1.2.1 checkpoint pair and matching recording, with hashes and project-use authorization in [the voice record](../docs/voices/mambo.txt). Native GPT-SoVITS v2 output was compared against the independent upstream render and stage tensors. |
| GUI and HTTP | Native Chinese Windows editor, playback and stop, WAV export, cancellation and shared pitch-preserving speed (0.75–1.50×). Actual GUI and loopback HTTP tests passed. [API contract](../docs/HTTP.md) |
| Guest guides | [中文](../README.md) and [English](../README.en.md) are included in the installer and ZIP with the screenshot and sample PowerShell request. The request generated a 2.031-second WAV at 1.10×. |
| Distribution cleanup | Removed 16,007,382,221 bytes of obsolete builds from dist. Tested baselines remain under artifacts/release-e23, artifacts/release-e19 and artifacts/baseline-formant. |

## Verified delivery

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| EasyManbo-Mambo-Setup.exe | 809,479,448 | `4c615e47d364cc92ae29d70440a073cdee7b9946cc575c2db20ba934fec9e5d7` |
| EasyManbo-Mambo.zip | 811,308,717 | `16fcc7ada39c70ba68f72d889c6f22dc5a028e07f9831b55daaed0c2dbdba2d4` |

The unpacked package is 945,973,410 bytes. The installed app including its uninstaller is 946,030,540 bytes. Setup matched all 54 portable files, refused installation over an occupied directory and preserved the user's exported WAV on uninstall. Installed GUI synthesis at 1.25×, physical playback, cancellation and concurrent HTTP checks passed. See `artifacts/mambo-guide-install.log` and `artifacts/安装 验证 ltt42j1s/result.json`. E26 changed the two guides and regenerated the file inventory. The engine and voice match E23–E25.

## Execution and quality evidence

- Windows 11 x64, Core Ultra 5 125H, physical Intel Arc (32.0.101.9175) and AI Boost NPU (32.0.100.5540). E25 recorded eight NPU calls and seven GPU calls across four entries, with no fallback. One long passage generated 13.01 seconds of audio in 27.46 seconds. CPU-only and both single-accelerator fallback routes also produced speech.
- Default is the reference-aligned high-precision encoder. The W8 evaluation ZIP is 530,364,386 bytes. Ten of eleven paired seeded WAVs were identical, but the long passage differed and showed two more raw ASR edits. Keep W8 local pending blind listening.
- Retained zlib after measuring a 110.03-second install with solid LZMA against 8.85 seconds with zlib. E16–E26 in [EXPERIMENTS.md](EXPERIMENTS.md) give test commands, artifacts and measurement conditions.

## Remaining external verification

1. Have independent listeners evaluate the Mambo renders, particularly pair 5 in `artifacts/mambo-w8-listening/听评.md`. The speaker and transcription metrics are recorded in E22–E24.
2. Run the fresh-machine, offline, standard-user acceptance procedure in [BUILD.md](../docs/BUILD.md) and record drivers, peak memory and cache growth. The current installer checks ran on the development PC.
3. The owner authorized the voice for this project. General public redistribution terms for the voice assets remain unspecified. No release has been uploaded.

## Active follow-up (E27 onward)

Owner order: (1) long-form text through GUI and HTTP, (2) modern lightweight desktop UI, (3) approachable Chinese and English guides, (4) clean dist. Keep E26 intact until replacement passes. First inspect model chunking, audio storage, HTTP limits and GUI output, then run long-form and cancellation regressions, followed by UI and installer checks. All working files stay inside the repository.

E27 checkpoint: The native release candidate streams UTF-8 manuscripts and spools PCM with automatic cleanup. A chunked raw upload above 16 MiB passed. The first 605-character JSON run produced only 10 of 34 sentences in 65 seconds. Found the pinned Genie guardian closed the channel on a 60-second wait timeout while the worker still ran. Fix its completion test and independently verify the returned chunk count. Rerun tools/check_long.py with the corrected engine, keep E26 in dist.

Corrected E27 PASS: the 605-character manuscript produced all 34 segments over 222.00 seconds, 117.03 seconds of audio and 34 additional calls to each physical accelerator, no fallback. A real GUI file round trip (8,528-byte UTF-8 BOM document) exported 6.63 seconds at 1.25×, restored the editor draft, played on waveOut and passed cancellation/HTTP checks on CPU. First UI automation attempts typed into the wrong native file-picker field; exercised the correct filename field, now using a stable initial filter. E28 native studio is built; next inspect actual screenshots at minimum and enlarged sizes, test unattended picker, refine both guides and package.

E28 PASS: actual studio screenshots at 1288×938 and 1448×1058 reviewed; embedded icon, compiled native UI, live waveform and character counter verified. UTF-8 file-dialog regression now runs unattended. E27 also passed RIFF/RF64 size-field checks and disk-backed WAV read/export. Next: rewrite guest guides, refresh package, compare payloads, verify installer and retain only current outputs in dist.

E29 underway: both guest guides and the API examples now cover a first take, long documents, disk space and RF64. Build final candidate under artifacts/reading-release/EasyManbo-Mambo, package and run tools/check_install.py against its ZIP before replacing anything in dist. See artifacts/reading-{build,package,install}.log. Also run a 605-character GUI paste with --paste and docs' curl example. Recover by checking logs and digests first. E26 still occupies dist.

E30 final bounded-resource check: the pinned scheduler kept every finished task until shutdown. A 40,000-task physical host stress test used 12,632,064 extra private bytes from task 4,000 to 40,000. Reclaim only ready futures on the next submit. The original APIs already treat missing IDs as completed and noncancellable. Build CheckScheduler, repeat the same stress and repeat final app acceptance from artifacts/studio-release; archive E26 only after this successor passes. E29 packages remain under artifacts/reading-release while this runs.

E30 stress PASS (8,192-byte increase, independent gated run 0), CPU client disconnect/cleanup PASS. Real E29 GUI paste produced 94.195 s at 1.25×. Final E30 staged directory is 946,045,645 bytes; relative to E29 only the executable differs. In progress: final long HTTP under artifacts/studio-release-long (log next to directory), NSIS installer and installed GUI round trip at artifacts/studio-release-{package,install}.log. After those pass, move the outgoing E26 set to artifacts/release-e26 and the E30 set to dist. Verify final hashes and commit the handoff.
