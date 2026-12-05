<div align="center">

<img src="studio/ui/manbolize.svg" alt="Manbolize logo" width="92" height="92">

<h1>Manbolize · Mandarin TTS with Mambo</h1>

<p><strong>Lightweight, offline Mandarin text-to-speech for Windows—ready out of the box.</strong></p>

English | [中文指南](README.md)

</div>

Turn a quick line of dialogue, a voiceover script, or an entire manuscript into natural Mandarin speech using the Mambo voice. **Manbolize** runs completely offline on your PC and exports clean WAV audio—no internet connection, Python environment, or administrator privileges required.

Manbolize ships with two desktop interfaces and a built-in local HTTP API:

- **Manbolize Studio** (`ManbolizeStudio.exe`): A modern workspace built for serious dubbing and long-form scripts, featuring **autosaved workspaces, segment coloring, incremental generation, waveform navigation,** and **alternative takes**.
- **Classic Window** (`Manbolize.exe`): A lightweight traditional interface that runs without WebView2.

![Manbolize Studio playing speech while it generates the next segment](docs/studio.png)

## Features

- **Fully Offline & Self-Contained**: Voice checkpoints, models, and runtime dependencies are bundled in the app. Supports compatible Intel accelerators and automatically falls back to CPU execution.
- **Incremental Generation Without Redoing Everything**: Studio colors script segments and caches generated audio; when you edit part of a manuscript, only the affected segments are regenerated.
- **Play While Generating & Audition Takes**: With autoplay enabled, playback starts as soon as the first segment finishes. Click the waveform in Studio to seek, and audition or switch between alternative takes via **样本** (_Takes_).
- **Automatic Long-Form Segmentation**: Splits long manuscripts at sentence and phrase boundaries and exports a single recording—automatically switching to **RF64** when exceeding standard WAV size limits.
- **Tempo Control Without Pitch Shift**: Adjust reading speed between **0.75 ×** and **1.50 ×** while preserving natural pitch.
- **Local HTTP API**: Expose a local endpoint (`127.0.0.1:9880`) so external scripts and desktop apps on your PC can synthesize speech with Mambo.

---

## Installation & Requirements

### System Requirements

- **OS**: 64-bit Windows 11 (standard user account; no administrator privileges required).
- **WebView2 (for Studio)**: Studio relies on Microsoft Edge WebView2, which is included on most Windows 11 installations. If it is missing, use the Classic Window (`Manbolize.exe`) or install the **Evergreen Standalone Installer** from [Microsoft WebView2 Downloads](https://developer.microsoft.com/microsoft-edge/webview2/#download-section).
- **Hardware**: Supports compatible Intel accelerators as well as standard CPU execution.
- **Disk Space**: Both interfaces together require approximately **953 MB**.

### Setup Options

Releases follow the `vYYYY-MM-DD-NN` CalVer format and can be downloaded from [GitHub Releases](https://github.com/hsfzxjy/Manbolize/releases):

- **Installer (Recommended)**: Run the `-setup.exe` asset and choose an empty destination folder for a fresh install (default: `%LOCALAPPDATA%\Manbolize\Mambo`). Launch either interface afterward from the Manbolize group in the Start menu.
- **Portable Edition**: Fully extract the `-portable.zip` archive while keeping all extracted files together, then run `ManbolizeStudio.exe` or `Manbolize.exe`.

### Updating & Uninstalling

- **Update**: Close both interfaces and run `-update.exe` against your existing CalVer installation directory. Updates preserve your voice data and user files. If the updater reports an incompatible voice, run the full `-setup.exe` installer instead. If upgrading from a legacy build, install your first CalVer release into a fresh folder.
- **Uninstall**: Select **Manbolize（曼波话）** in Windows **Installed Apps**, or run `Uninstall.exe` in the installation directory. For the portable edition, move any recordings you want to keep out of the folder before deleting it.

---

## Quick Start

> **Note:** The application UI is in Chinese. English translations for each control are provided below.

1. Launch **Manbolize Studio** or the **Classic Window**. Wait until the voice setting shows **曼波 Mambo** and the status reads **就绪** (_Ready_).
2. Paste the following sample sentence into the text editor:
   > 清晨，我推开窗，河边的雾已经散了。
   > _(“I opened the window early in the morning. The mist by the river had cleared.”)_
3. Keep the speed at **1.00 ×**, or choose **0.90 ×** for a slower, more relaxed read:
   - In **Studio**, click **生成缺失文段** (_Generate missing segments_).
   - In **Classic**, click **生成语音** (_Generate_).
4. With autoplay enabled, playback begins as soon as the first segment finishes. In Studio, click anywhere along the waveform to jump to or seek within a segment, and use **样本** (_Takes_) to audition and select alternative takes.
5. Once complete, click **导出 WAV** (_Export WAV_) in Studio or **保存 WAV** (_Save WAV_) in Classic. Studio automatically saves your workspace and completed takes.

---

## Long-Form Reading

- **Opening Text Files**: Paste text directly, or click **打开文稿…** (_Open manuscript_) to import a UTF-8 `.txt` file. Studio imports the file into your current editable workspace; Classic reads the file directly, where **返回编辑** (_Back to editor_) restores your previous typed draft.
- **Incremental Edits & Cancellation**: After you edit a script, Studio reuses audio for unaffected segments, and **取消生成** (_Cancel generation_) preserves completed takes. Use the menu beside the generation button to create a new take for a selection or regenerate the entire script. In Classic, canceling restores the previous completed recording.
- **Storage & RF64**: Mono audio uses roughly **230 MB per hour**, so leave adequate disk space for both takes and the final export. Recordings exceeding standard WAV size limits automatically use **RF64**. Studio stores workspaces in `%LOCALAPPDATA%\local.easymanbo.studio\workspaces`, including when launched from the portable edition.

---

## Local HTTP API

To let another local application call Mambo, enable **本地 HTTP** (_Local HTTP_) in Studio or **本地 HTTP 服务** (_Local HTTP service_) in the Classic Window. Local clients can then connect via `127.0.0.1:9880`.

- Each open window loads its own independent engine and processes one manuscript at a time alongside its API endpoint.
- If you run the API from both interfaces simultaneously, assign a different port to each.
- Closing a window automatically stops its HTTP service.

See [API guide and whole-file example](docs/HTTP.md) for endpoint details and usage examples.

---

## FAQ

- **How do I adjust speaking speed?**
  Use **朗读速度** (_Reading speed_) on the left panel to pick a value between **0.75 ×** and **1.50 ×**, then generate again. This changes tempo while preserving pitch. When working with unfamiliar names, numbers, or characters with multiple pronunciations (heteronyms), preview a short clip first.
- **What if loading the voice fails?**
  For the portable edition, make sure you extracted the entire `-portable.zip` archive rather than running a standalone `.exe`. For the installer edition, try reinstalling into a fresh empty folder.
- **Can I run Manbolize without an Intel accelerator?**
  Yes. Systems without compatible Intel accelerators run synthesis on the CPU automatically.

---

## License & Voice Attribution

- **Source Code License**: This project is licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. Any modification, distribution, or networked use of the source code must comply with the terms of AGPL-3.0.
- **Voice Attribution**: The Mambo model checkpoints and reference recording are included with authorization from the project owner. Please verify the applicable rights before redistributing the voice. See [Voice source and scope of use](docs/voices/mambo.txt) for details.
