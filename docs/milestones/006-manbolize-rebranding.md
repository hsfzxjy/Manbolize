# 006 Manbolize rebranding

Status: Completed

## Objective and scope

Rename EasyManbo to Manbolize（曼波话） across the Win32 and Studio interfaces, the offline distribution and maintained guides. Integrate the supplied waveform without changing the existing layouts, voice inputs or loopback API contract.

## Acceptance and plan

- Use the retained Mambo distribution from 004 and source commit `a4a9d75` as the baseline. Keep its binaries, models and historical records available.
- Trace the logo, generate the Windows resources, build both applications, stage a separately named release candidate and check installed and portable contents.
- Exercise real Mandarin through both interfaces and the HTTP API. Verify actual device counters, icon resources, window and taskbar presentation, uninstall behavior and the documentation graphics.

## Progress and decisions

- The working tree was clean at `a4a9d75`. The legacy NSIS installer installs into an empty folder and has no Start Menu shortcuts or Windows uninstall registration. The installed and portable applications find their default voice beside the executable. A supported `files.json` can be opened from another directory.
- The host has an existing Studio WebView2 profile at `%LOCALAPPDATA%\local.easymanbo.studio`. Keep the internal Tauri identifier to reuse that profile. Voice selection, tempo and the HTTP listener settings are session-local.
- Built with `cmake --build build --config Release --target Manbolize CheckScheduler CheckRecording -j 4` and `cargo build --manifest-path studio/Cargo.toml --release --locked -j 4`. Both experimental overrides and Tauri bundling are disabled for the candidate.
- Traced the supplied 1254 × 1254 PNG (SHA-256 `46d998bf39dcfe13c546b0343d511497e7220bb1a03ff45f8a79a626aee7fd71`) into the [vector master](../../studio/ui/manbolize.svg). The built-in marks, icon resources, About dialogs, setup wizard and READMEs all derive from it. The obsolete ICO and PNG were removed after checking references.
- New installs default to `%LOCALAPPDATA%\Manbolize\Mambo` (or `Preview`). The latest installation of each edition owns its current-user shell entries. Existing install directories can be used side by side, and external prepared voices are opened through the existing manifest picker or `--profile`. Both new GUIs use one copy of the voice and runtime.
- Staged the candidate with `python -m tools.packaging.stage --name Manbolize-Mambo --voice artifacts/mambo-reference-voice --output-dir artifacts/manbolize-rebrand`. Its 18 staged voice files match the prior package's sizes and SHA-256 digests. The previous installer, ZIP and stage remain under `dist/`.
- Legacy references are confined to migration documentation, historical milestones, the reused Studio identifier, and validation fallbacks for the previous executable, DLL and benchmark environment names. Classic About is available from the window system menu. Studio About opens from the toolbar logo.

## Validation and results

Commands use the [build and integration checks](../BUILD.md#test-entry-points) from the repository root. Evidence is under `artifacts/manbolize-rebrand`.

| Check | Result |
| --- | --- |
| Native Release and locked Studio Release | PASS. Both executables report their new product names in Windows file metadata. Scheduler passed 40,000 tasks and the recording probe passed RIFF/RF64 and export checks. |
| Actual Windows branding | PASS. Launched both GUIs, generated Mandarin and inspected the window, taskbar and About icons. See the [Classic capture](../window.png) and [Studio capture](../studio.png). Both executables and Setup have ICO frames at 16, 24, 32, 48, 64, 128 and 256 px matching the canonical generated asset. |
| Logo and README | PASS. Regeneration matched committed assets byte for byte. The waveform silhouette had 0.983 intersection-over-union with the trace reference, with transparent corners and readable gradients at small sizes. Both READMEs rendered locally in light and dark Edge previews, and local links and image paths resolved in the repository and the portable payload. Hosted GitHub rendering was unavailable without a configured remote. |
| Loopback API and physical inference | PASS. `run_candidate` passed the response header, Mandarin, validation errors, tempo and contention in CPU and Intel modes. CPU had 9 CPU requests and zero accelerator calls. Intel had 11 NPU and 9 GPU calls including initialization, zero CPU-only requests and no fallback. The CPU disconnect test released text and audio spools and the synthesis slot. |
| GUI synthesis and shared DLL | PASS. Win32 cancellation, playback, WAV export and shared API passed. Studio exercised overlapping playback, seeking, cancellation, export and close, with 5 NPU and 4 GPU calls and no fallback. The shared-core stream check also passed. |
| Paired voice fidelity and legacy profile | PASS. Seed 4177 produced two byte-identical baseline and candidate WAV pairs for a short sentence and a four-segment passage. The renamed CLI also exported real Mandarin using the prior distribution's `files.json` on CPU. |
| Studio data directory | PASS. A normal launch used `%LOCALAPPDATA%\local.easymanbo.studio\EBWebView`, observed in the live WebView2 process. |
| Distribution build | PASS. The staged payload was 952,707,859 bytes. `tools.packaging.distribute` produced a ZIP of 813,545,786 bytes (SHA-256 `4542bb5b534a5db9d0d08123c17f4c374ef1929dcc50bb9584a7e150c479bde2`) and Setup of 811,725,208 bytes (SHA-256 `2072262d2e58d4fad3ce8207a979cf67e1d2e1e2a1113213d94c1cFF8104ca31`). Setup showed the bilingual product caption and the new default directory. |
| Full Mambo install and uninstall | PASS on the development host. All 59 ZIP files matched the installed bytes in a path with spaces and Chinese characters. Both installed apps synthesized Mandarin. Both Start Menu targets and icons, Installed Apps values and uninstaller icon frames matched. In-place reinstall refused the nonempty target with exit 2. Uninstall removed the registered entries and left the exported WAV byte for byte. |
| Installer ownership fixture | PASS. Two Preview installs using a small local fixture transferred shell entry ownership to the latest path. Removing the older install preserved the newer entries. Removing the latest cleaned up the shortcuts and registration. |
| Static checks | PASS. Ruff lint and formatting, Cargo formatting, JavaScript syntax and Git whitespace with the repository's existing CRLF. |

Candidate binaries, generated reports and auxiliary captures are kept outside Git. The committed images replace stale README screenshots and the maintained generator reproduces the packaged artwork. The clean-host offline install and separate voice redistribution approval remain open from 004. The rebrand candidate is local.
