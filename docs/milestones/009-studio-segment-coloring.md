# 009 Studio segment coloring

Status: Completed

## Objective and scope

Replace the Studio textarea mirror with directly styled inline text elements. Preserve the plain-text workflow and native synthesis ranges, including editing, Undo/Redo, IME, scrolling, and timeline correspondence.

## Acceptance and plan

- Use the verified 008 staged package as the baseline. Its Studio executable is 6,445,568 bytes.
- Evaluate a small editor using real inline mark spans and the existing UTF-16 range contract. Keep the bundled editor local and preserve the Cargo-only application build.
- Validate wrapped Mandarin and mixed Unicode, overlap with selections and playback, transient edits, long scripts, composition, and the existing workspace synthesis workflow in WebView2.
- Check the distribution and notices, compare sizes, inspect screenshots, and review the complete artifact tree.

## Progress and decisions

- Started at `e09ddd4` with only the untracked attachment. The 008 mirror can wrap text independently of the textarea. CodeMirror 6 provides inline mark elements and manages composition, wrapping, and history in a single editable document.
- Imported CodeMirror's state and view, standard text navigation and history. Its inline spans carry the segment color, selected, playing, and stale states. The app keeps UTF-16 offsets and can preserve unaffected marks until the splitter replies. The bundle uses Tauri's stylesheet nonce and the existing CSP.
- The esbuild recipe and npm lock reproduce the vendored bundle and MIT notices. A clean `npm ci` followed by `npm run check` verified both. Cargo embeds the checked-in asset in ordinary builds. The bundle SHA-256 is `0c712a0a7665a4980408dc9b86e6a6ecd3afe3ce39b98cd1cedf09b400ced8e2`.
- Compared the prepared voice inventory, Classic executable, and shared core DLL with the 008 stage. The hashes matched. No voice breakpoint is needed.

## Validation and results

| Check | Evidence |
| --- | --- |
| Editor and alignment | PASS. The actual WebView2 test checked that inline spans contained the precise synthesis text, had CSS backgrounds, and wrapped over multiple visual lines in the compact window. It exercised cross-segment selection, plain-text paste with a rich-text payload, supplementary Unicode, scrolling, Undo/Redo and WebView2 composition events. |
| Windows file dialogs | PASS. The native picker imported a Unicode-named UTF-8 BOM manuscript as editable, marked text. The save dialog exported 3.99 s of unclipped Mandarin. A fresh-process start reached ready in 20.76 s for the baseline and 21.16 s for the candidate in the paired picker runs. |
| Studio regressions | PASS. `tests.integration.check_workspaces --screenshots` exercised workspace switching and restoration, one-segment regeneration, takes, cancellation, playback, and PCM-checked export. Real Mandarin rendered with 5 NPU and 4 GPU calls and zero fallback calls. |
| Size and latency | Raw frontend source grew from 57,014 to 321,409 bytes. The Studio executable grew from 6,445,568 to 6,527,488 bytes. The staged payload grew by 92,682 bytes including the notices. The 108,900-code-unit paste reached authoritative segmentation in 0.586 s in this run. |
| Build and package | PASS. Locked Cargo Release, the development package stage, reproducible npm assets, inclusion of editor notices, Ruff and JavaScript syntax checks. |

The [compact screenshot](../../artifacts/studio-segment-coloring-validation/11-compact-multiple-workspaces.png) shows the styled inline text across several visual lines. The [Studio screenshot](../studio.png) shows selection and playback. Physical Windows IME entry remains unverified. The live suite exercised WebView2 composition and commit events.

Reviewed all 295 pre-existing top-level entries in `artifacts/`, covering 2,143 files and 11,154,872,664 logical bytes. The 008 screenshots remain a comparison baseline. The profiles, packages, and existing measurements retain their uses. No additional obsolete outputs were identified. The new screenshots and timings are under `artifacts/studio-segment-coloring-validation`. Generated test workspaces and package staging remain under `scratch/`.

### Palette refinement

The first inline palette was too close to the dark editor canvas. Increase the fill contrast and separate adjacent units with teal and muted violet. Carry status through edge accents and the stale underline so the base fills remain visible. Rebuild locked Studio, then run the workspace check and inspect the compact and playing screenshots.

PASS. Locked Cargo Release and the full workspace check passed with real Mandarin on Intel. The fill-to-canvas contrast ratios rose from 1.29 and 1.33 to 2.79 and 2.38. Text contrast on the new fills is 5.30 and 6.22. The [compact](../../artifacts/studio-segment-palette-validation/11-compact-multiple-workspaces.png) and [playing](../../artifacts/studio-segment-palette-validation/05-playing-during-generation.png) captures show wrapping and status accents.

Reviewed 296 existing artifact entries. The previous palette captures remain useful for comparison. Kept the two new captures and timing report, with the test workspace under `scratch/`.
