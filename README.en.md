# Manbolize · Mandarin TTS with Mambo

<img src="studio/ui/manbolize.svg" alt="Manbolize logo" width="84" height="84">

[中文指南](README.md)

**Manbolize** is an offline Mandarin Chinese text-to-speech (TTS) desktop app powered by the Mambo voice. Whether you need a quick voiceover line or a full-length narration, you can generate speech locally and export the result as a WAV file—no internet connection required, with voice checkpoints and models bundled right in the app.

Manbolize ships with two desktop interfaces and a built-in local HTTP API:

- **Manbolize Studio** (`ManbolizeStudio.exe`): A modern UI featuring an interactive waveform to scrub through generated audio.
- **Classic Window** (`Manbolize.exe`): A lightweight traditional interface that runs without WebView2.

![Manbolize Studio playing speech while it generates the next segment](docs/studio.png)

## Features

- **Fully Offline & Self-Contained**: Voice models and runtime dependencies are bundled with the app. Supports Intel accelerators and falls back smoothly to CPU-only synthesis.
- **Play While Generating**: Playback starts as soon as the first audio segment is ready, with pause, resume, stop, and waveform seeking (in Studio).
- **Automatic Long-Form Segmentation**: Splits long manuscripts at sentence and phrase boundaries, tracks progress by segment, and merges everything into a single recording (automatically using RF64 when exceeding standard WAV size limits).
- **Tempo Control Without Pitch Shift**: Adjust reading speed from **0.75× to 1.50×** while preserving natural pitch.
- **Local HTTP API**: Expose a local endpoint (`127.0.0.1:9880`) so other apps or scripts on your PC can synthesize speech using Mambo.

---

## Installation & Requirements

### System Requirements

- **OS**: 64-bit Windows 11 (standard user account; no administrator privileges required).
- **WebView2 (for Studio)**: Studio relies on Microsoft Edge WebView2, which is included on most Windows 11 systems. If it is missing, use the Classic Window (`Manbolize.exe`) or install the **Evergreen Standalone Installer** from [Microsoft WebView2 Downloads](https://developer.microsoft.com/microsoft-edge/webview2/#download-section).
- **Hardware**: Supports compatible Intel accelerators as well as standard CPU execution.
- **Disk Space**: Both interfaces together require approximately **953 MB**.

### Setup Options

Choose a complete package from [GitHub Releases](https://github.com/hsfzxjy/Manbolize/releases) when available. Releases use the format `vYYYY-MM-DD-NN`.

- **Installer**. Run the `-setup.exe` asset and pick an empty destination for a fresh install. The default path is `%LOCALAPPDATA%\Manbolize\Mambo`. Open either interface from the Manbolize group in Start.
- **Portable edition**. Extract the entire `-portable.zip` asset and run `ManbolizeStudio.exe` or `Manbolize.exe` in the extracted folder.

### Updating & Uninstalling

- **Update**. Close both interfaces and run `-update.exe` against your existing CalVer installation. The update preserves the voice and user files. If the update reports an incompatible voice, run the complete Setup instead. For a legacy installation, use a fresh folder for the first CalVer release.
- **Uninstall**: Choose Manbolize（曼波话） in Windows Installed Apps or run `Uninstall.exe` in the installation directory. For the portable edition, move any saved recordings out of the folder before deleting it.

---

## Quick Start

> **Note:** The application UI is in Chinese. English translations for each label are provided below.

1. Launch **Manbolize Studio** or the **Classic Window**. Wait until the voice setting shows **曼波 Mambo** and the status reads **就绪** (_Ready_).
2. Paste the following sample sentence into the text editor:
   > 清晨，我推开窗，河边的雾已经散了。
   > _(“I opened the window early in the morning. The mist by the river had cleared.”)_
3. Keep the speed at **1.00 ×** (or choose **0.90 ×** for a slower, more relaxed pace) and click **生成语音** (_Generate_).
4. Playback starts as soon as the first segment finishes generating. Use **暂停** (_Pause_), **继续** (_Resume_), and **停止** (_Stop_) to control playback, or click anywhere along the generated waveform in Studio to seek.
5. Once generation completes, click **导出 WAV** (_Export WAV_) in Studio or **保存 WAV** (_Save WAV_) in the Classic Window. Be sure to save any take you want to keep before generating a new one or closing the app.

---

## Long-Form Reading

- **Opening Text Files**: Paste text directly, or click **打开文稿…** (_Open manuscript_) to load a **UTF-8 `.txt` file** (in Windows Notepad, select UTF-8 under _Save as_). The editor displays the loaded file path; click **返回编辑** (_Back to editor_) anytime to return to your previous typed draft.
- **Segmentation & Cancellation**: Longer pieces may take several minutes or more, with the status showing completed segments. Click **取消** (_Cancel_) if you want to revise the text—your previously completed take remains available for playback and saving.
- **Temporary Storage & RF64**: For book-length manuscripts, open the `.txt` file directly. Manbolize buffers generated audio to temporary disk storage as it runs—about **230 MB per hour of audio**. If you export to the same drive, ensure enough free space for both the temporary cache and the final file. Recordings exceeding standard WAV size limits are saved automatically as **RF64**, which requires an RF64-compatible player or audio editor.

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
  Use **朗读速度** (_Reading speed_) on the left panel to pick a value between **0.75 ×** and **1.50 ×**, then generate again. This adjusts tempo while preserving pitch. When working with unfamiliar names, numbers, or characters with multiple pronunciations (heteronyms), preview a short clip first.
- **What if loading the voice fails?**
  Make sure you extracted the entire `Manbolize-Mambo.zip` archive (not just the executable), or reinstall to a fresh empty folder.
- **Can I run Manbolize without an Intel accelerator?**
  Yes. Systems without compatible Intel accelerators will run synthesis on the CPU.

---

## Voice License & Attribution

The Mambo model checkpoints and reference recording are included with authorization from the project owner. Please verify the applicable rights before redistributing the voice. See [Voice source and scope of use](docs/voices/mambo.txt) for details.
