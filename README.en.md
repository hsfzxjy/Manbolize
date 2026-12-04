# EasyManbo · Read Mandarin aloud with Mambo

[中文指南](README.md)

Paste a line of dialogue or open a whole manuscript. EasyManbo reads it in the Mambo voice and lets you save the result as a WAV. The voice and models come with the app, so you can record offline.

![EasyManbo Studio playing speech while it generates the next segment](docs/studio.png)

## Make your first recording

1. Open **EasyManbo-Mambo-Setup.exe** in the supplied `dist` folder. Choose an empty folder and launch Studio from the last installer screen. Both interfaces fit in about **953 MB** on 64-bit Windows 11. A standard user account is enough.
2. The controls are in Chinese. Wait for **曼波 Mambo** under the voice settings and **就绪** (ready) in the status area. Paste **清晨，我推开窗，河边的雾已经散了。** in the editor. It means “I opened the window early in the morning. The mist by the river had cleared.”
3. Leave the speed at **1.00 ×** and click **生成语音** (generate). Playback begins as audio becomes available. Use **暂停** (pause), **继续** (resume) and **停止** (stop) to control listening. In Studio, click the waveform to seek anywhere in the available audio. For a more leisurely reading, choose **0.90 ×** and generate again.
4. After generation finishes, click **导出 WAV** in Studio or **保存 WAV** in the classic window. Save any take you want to keep before closing the app or generating a new one.

Launch `EasyManboStudio.exe` for Studio or `EasyManbo.exe` for the classic window. If you accepted the default location, paste `%LOCALAPPDATA%\EasyManbo\Mambo` into the File Explorer address bar. Studio uses Microsoft Edge WebView2, included on ordinary Windows 11 installations. If it is missing, open the classic window or install the **Evergreen Standalone Installer** from Microsoft. [WebView2 downloads](https://developer.microsoft.com/microsoft-edge/webview2/#download-section)

## Read a longer piece

Paste the whole piece into the editor, or click **打开文稿…** (open manuscript) and choose a **UTF-8 .txt file**. In Windows Notepad, you can select UTF-8 under **Save as**. When you open a file, the editor shows its path. Click **返回编辑** (back to editor) to return to the draft you were typing.

Click **生成语音** once. EasyManbo splits the text at sentence and phrase boundaries, reads it in order and joins the audio into one recording. The status shows how many segments have finished. A long piece can take several minutes or more. Click **取消** (cancel) if you want to revise it. Your previous completed take stays available after cancellation.

For a book-length manuscript, open the text file directly. EasyManbo writes the audio to temporary storage as it works. One hour of sound takes about **230 MB**. If you save to the same drive, allow space for both the temporary recording and the exported copy. Recordings that outgrow standard WAV use RF64 and need an RF64-compatible player or editor.

## Everyday questions

| What would you like to do? | How |
| --- | --- |
| Use the portable edition | Fully extract **EasyManbo-Mambo.zip**, then run either executable. Keep the extracted files together. |
| Change the pace | Use **朗读速度** on the left. Choose from **0.75 × to 1.50 ×** and generate again. This changes the tempo while preserving pitch. Preview unfamiliar names, dates and words with more than one reading before saving a final take. |
| Recover from a voice-loading error | Extract the entire ZIP again or install a fresh copy in an empty folder. The app can also use the CPU on systems without compatible Intel accelerators. |
| Update or remove EasyManbo | Install the new version in a different empty folder. To remove an installed copy, run its `Uninstall.exe`. For the portable edition, move your recordings somewhere safe before deleting the folder. |

## Connect another app

Start **本地 HTTP** in Studio or turn on **本地 HTTP 服务** in the classic window to let another app on this PC use Mambo at `127.0.0.1:9880`. The API and its window share one engine and read one manuscript at a time. Each open interface loads its own engine, and each service needs its own port. Closing its window stops that service. [API guide and whole-file example](docs/HTTP.md)

The project owner authorized the Mambo checkpoints and reference recording for this project. Check the relevant rights before redistributing the voice. [Voice source and scope of use](docs/voices/mambo.txt)
