# EasyManbo · Local Mambo speech for Windows

[中文指南](README.md)

EasyManbo reads Mandarin text aloud in the Mambo voice on Windows 11 x64. Preview the result and save a **32 kHz, 16-bit mono WAV**. The Mambo voice, GPT-SoVITS v2 models and native runtimes are included. Installation and speech generation work offline without an account, Python, PyTorch or CUDA. The desktop controls are in Chinese.

## Install and make your first recording

The project delivery folder, `dist`, contains the installer and portable ZIP. To reopen an installed copy, start `EasyManbo.exe` from the folder you selected. The default is `%LOCALAPPDATA%\EasyManbo\Mambo`.

1. Open **EasyManbo-Mambo-Setup.exe**, choose an empty folder and launch the app from the final installer screen. Setup installs for the current user. For the portable edition, fully extract **EasyManbo-Mambo.zip** and open **EasyManbo.exe** from the extracted folder. The portable ZIP is about 811 MB and the extracted or installed files occupy about 946 MB. Allow room for both if keeping the archive.
2. Wait for **曼波 Mambo** and **就绪** (ready). Opening the app verifies and loads the voice. This took about 14–18 seconds on the tested PC. Enter **清晨，河边的雾散了。** in the text box, leave the speed at **1.00 ×** and click **生成语音** (generate).
3. When generation finishes, the duration and speed appear below the editor. Click **播放** to listen, click again to stop, or choose **保存 WAV** to save the recording.

![The EasyManbo window with the Mambo voice, speed selector and a completed Mandarin recording](docs/window.png)

## Reading controls

| Control | What it does |
| --- | --- |
| 语速 · Speed | Choose 0.75, 0.90, 1.00, 1.10, 1.25 or 1.50× and generate again. Playback and export use the same audio. At 1.00× you hear the model's original timing. Other values change the finished speech tempo while preserving pitch. |
| 朗读文本 · Text | The counter tracks the 500 UTF-16-unit limit. Most Chinese characters count as one unit and some emoji count as two. Split longer passages across requests. |
| 取消 · Cancel | Stops the generation in progress. |
| 更换音色… · Change voice | With the HTTP service off, open the `files.json` of another authorized, compatible fixed v2 voice pack. The choice lasts for this session. Restarting restores Mambo. |

## Use the local API

Select **本地 HTTP 服务** to enable the listener at `127.0.0.1:9880`. The desktop and API share one loaded engine and accept one synthesis at a time. Closing the app stops the listener. This PowerShell example writes `mambo.wav` in the current directory.

```powershell
$body = @{
    model = 'gpt-sovits'
    voice = 'mambo'
    input = '清晨，河边的雾散了。'
    speed = 1.10
} | ConvertTo-Json
Invoke-WebRequest -UseBasicParsing -Method Post -Uri 'http://127.0.0.1:9880/v1/audio/speech' -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -OutFile 'mambo.wav'
```

The API accepts a numeric speed from 0.75 through 1.50. Omitting it uses 1.00. For device diagnostics, error responses and headless operation, see the [HTTP reference](docs/HTTP.md).

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The voice fails to load | Extract the entire ZIP into an empty folder or reinstall. Keep the executable, DLLs, `files.json` and the `voice` folder together. |
| An accelerator fails to initialize | Open PowerShell in the app folder and run `.\EasyManbo.exe --cpu`. The Intel route was tested on a Core Ultra 5 125H with Arc integrated graphics and an AI Boost NPU. Speed depends on hardware and drivers. |
| The port is occupied or a request returns 429 | Choose another port before enabling the listener and update the client URL. For 429, wait for the active generation to finish and retry. |
| Updating or removing the app | Install the next version into a new empty folder. Run `Uninstall.exe` in the installed folder to remove the installed edition. For the portable edition, move any recordings you want to keep before deleting the extracted folder. |

The project owner authorized the Mambo checkpoints and reference recording for this project. Check the relevant rights before redistributing the voice. Preview proper names and characters with multiple readings before exporting. [Voice source and scope of use](docs/voices/mambo.txt)
