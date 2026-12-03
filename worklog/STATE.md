# Current release candidate

The four follow-up requirements are complete. The verified E30 Mambo studio is in `dist/`. Double-click `dist/EasyManbo-Mambo/EasyManbo.exe` for the portable app or use the per-user installer. The previous verified E26 release is preserved under `artifacts/release-e26/`.

| Owner requirement | Delivery and verification |
| --- | --- |
| Long manuscripts in GUI and HTTP | Paste into the editor, open a UTF-8 .txt file or POST a document. Text-file mode and the raw HTTP route have no application-level manuscript size limit. The shared engine splits at sentence/phrase boundaries and uses disk-backed PCM, bounded playback/download buffers and automatic scratch cleanup. Long audio uses RF64 when needed. |
| Modern lightweight desktop | Resizable native Windows studio with a manuscript editor, format-aware file picker, voice and speed settings, progress, cancellation, a waveform of the completed take, playback and WAV export. GUI and HTTP use one engine. The native executable is 1,714,176 bytes. All model and runtime hashes match E26. |
| Beginner guides | [中文](../README.md) and [English](../README.en.md) are bundled with an actual [window screenshot](../docs/window.png). The packaged [HTTP guide](../docs/HTTP.md) has working PowerShell JSON and whole-file curl examples. File upload defaults to the active voice. |
| Clean dist | Exactly three entries: the unpacked app folder, installer and portable ZIP. Archived the outgoing E26 set after installer and long-manuscript verification. No experimental files, development tools or previous release packages in dist. |

## Delivery details

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| EasyManbo-Mambo-Setup.exe | 809,528,069 | `4f79c4619c46e320861316501acf20a6bcc403b64288776531a83b739d8bfb73` |
| EasyManbo-Mambo.zip | 811,358,424 | `b18810243233597e96d96225f3fa86f54bad6ba13176fd0d2f075f70d0424993` |

The unpacked app is 946,045,645 bytes. Installed size including uninstaller is 946,102,775 bytes. On the Windows 11 development PC, all 54 installed files matched the portable archive. The installed GUI generated a 1.940-second recording at 1.25× and played it on the audio device. Setup refused an occupied destination (exit 2). Uninstall preserved the exported recording byte-for-byte. Evidence in `artifacts/studio-release-install.log`, `artifacts/安装 验证 o5_xiexv/result.json` and `artifacts/studio-promotion.log`.

## Long-form evidence

- Final release HTTP: 605 characters, 34 completed segments, 117.03 seconds of mono 32 kHz PCM in 201.31 seconds. On the Core Ultra 5 125H both physical counters advanced by 34, with no fallback. Intel Arc driver 32.0.101.9175; AI Boost NPU driver 32.0.100.5540. Evidence in `artifacts/studio-release-long/long.json` and `manuscript.wav` in that directory.
- GUI: the same manuscript pasted at 1.25× produced 94.195 seconds with export and playback. A separate UTF-8 BOM file-picker run restored the draft and saved a valid WAV. See `artifacts/reading-long-editor.log` and `artifacts/studio-final-gui.log`. The E29 and E30 GUI code and model pack match. E30 additionally bounds the completed-task registry.
- A chunked plain-text upload over 16 MiB passed. JSON accepts up to 16 MiB per request. The 180-second stall timer applies per segment. The previous 60-second upstream stream truncation was reproduced and repaired. Client disconnect released input/output scratch files and the synthesis slot. RF64 header threshold and disk-backed export passed a synthetic size-boundary test; an 18-hour synthesis has not been run.
- At 40,000 scheduler tasks, growth in private memory after warmup fell from 12,632,064 to 8,192 bytes. The independent pass with the regression gate observed zero growth. Reports and exact commands for these tests are in E27–E30 of [EXPERIMENTS.md](EXPERIMENTS.md).

## Reproduction and outstanding acceptance

Build on a fresh checkout using [BUILD.md](../docs/BUILD.md) and [MAMBO.md](../docs/MAMBO.md). For this local delivery use the development Python to run `tools/check_long.py dist/EasyManbo-Mambo artifacts/new-long` and `tools/check_install.py dist/EasyManbo-Mambo-Setup.exe dist/EasyManbo-Mambo.zip`. Keep the current release intact when staging a new candidate.

The conservative Mambo voice remains the default. The W8 candidate matched 10/11 seeded WAVs and remains a local evaluation artifact. Independent blind listening and an offline install on a separate clean Windows system are still open. The owner authorized MamboTTS v1.2.1 checkpoints and reference audio for project use. General public redistribution rights for these assets remain unspecified. No remote release was made. [Voice provenance](../docs/voices/mambo.txt)
