# EasyManbo 曼波本地朗读

[English guide](README.en.md)

EasyManbo 在 Windows 11 x64 上把中文文字读成曼波（Mambo）的声音。输入一句话，试听后即可保存为 **32 kHz、16 位、单声道 WAV**。曼波音色包、GPT-SoVITS v2 模型和运行库均随包提供。安装和朗读都可以离线完成，无需账号、Python、PyTorch 或 CUDA。

## 安装与首次朗读

在项目交付目录 `dist` 中可以找到安装包和便携 ZIP。安装版以后可从所选目录打开 `EasyManbo.exe`，默认位置是 `%LOCALAPPDATA%\EasyManbo\Mambo`。

1. 双击 **EasyManbo-Mambo-Setup.exe**，选择空文件夹。安装器按当前用户安装，完成时可直接启动。使用便携版时，将 **EasyManbo-Mambo.zip** 完整解压，再双击其中的 **EasyManbo.exe**。便携 ZIP 约 811 MB，解压或安装后约占 946 MB。保留压缩包时请为两份文件预留空间。
2. 窗口显示 **曼波 Mambo** 和 **就绪** 后，在“朗读文本”中输入「清晨，河边的雾散了。」。保持 **1.00 ×**，点击 **生成语音**。首次打开需要校验并载入模型，在测试电脑上约需 14–18 秒。
3. 生成完成后，左下方会显示音频时长和本次语速。点击 **播放** 试听，再次点击可停止。点击 **保存 WAV** 选择文件名和位置。

![EasyManbo 窗口，显示曼波音色、语速选择和已生成的朗读](docs/window.png)

## 调整朗读

- **语速** 提供 0.75、0.90、1.00、1.10、1.25 和 1.50 倍速。选好后重新生成，试听与导出的 WAV 使用同一速度。1.00 倍保留模型原始节奏，其余档位在合成后调整时长并保持音高。
- **字数** 显示输入框已用长度，每次最多 500 个 UTF-16 单元。常用汉字通常占一个单元，部分表情占两个。可在生成时点击 **取消**。更长的文章可分段朗读。
- **更换音色…** 可打开另一个兼容且获授权的固定 v2 音色包中的 `files.json`。切换前关闭本地 HTTP 服务。选择对本次会话有效，重新启动会载入随附的曼波音色。

## 供其他程序调用

勾选 **本地 HTTP 服务** 即可在 `127.0.0.1:9880` 调用当前音色。它和窗口共用一个引擎，同一时间接受一个朗读任务。退出应用会关闭服务。以下 PowerShell 命令会在当前目录生成 `mambo.wav`。

```powershell
$body = @{
    model = 'gpt-sovits'
    voice = 'mambo'
    input = '清晨，河边的雾散了。'
    speed = 1.10
} | ConvertTo-Json
Invoke-WebRequest -UseBasicParsing -Method Post -Uri 'http://127.0.0.1:9880/v1/audio/speech' -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -OutFile 'mambo.wav'
```

接口支持 0.75 到 1.50 之间的数值语速，省略时为 1.00。设备状态、错误码和无窗口运行见 [本地 HTTP 接口](docs/HTTP.md)。

## 常见问题

| 情况 | 处理方法 |
| --- | --- |
| 音色载入失败 | 将完整压缩包重新解压到空文件夹，或重新安装。程序、运行库、`files.json` 和 `voice` 文件夹需要放在一起。 |
| 设备初始化有问题 | 在程序目录打开 PowerShell，运行 `.\EasyManbo.exe --cpu`。已实测 Core Ultra 5 125H 上的 Intel Arc 集显和 AI Boost NPU 联合执行，硬件和驱动会影响速度。 |
| 端口被占用或收到 429 | 勾选服务前先改端口，并同步更新客户端地址。收到 429 时，等待正在进行的朗读结束后重试。 |
| 更新或卸载 | 更新时选择新的空目录。安装版运行安装目录中的 `Uninstall.exe`。便携版可先移走需要保留的 WAV，再删除解压目录。 |

本项目中的曼波权重和参考录音已获项目所有者授权使用。独立转发或再发布音色前，请核实相应权利。多音字和专名的读音建议在导出前试听。[音色来源与使用范围](docs/voices/mambo.txt)
