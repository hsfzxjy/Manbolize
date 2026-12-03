# EasyManbo · Windows 本地语音

EasyManbo 在本机使用 GPT-SoVITS v2 将中文转为 32 kHz 单声道 WAV。当前发行候选版附带合成参考测试音色 `formant`。曼波角色权重和录音的授权仍待核实。测试音色使用通用神经模型和本项目生成的参考音频。

## 安装和使用

1. 在 `dist` 双击 **EasyManbo-Setup.exe**，选择空目录，完成后打开应用。便携版可解压 **EasyManbo.zip**，双击 **EasyManbo.exe**。运行库、模型和词典均已随包提供，可以离线使用。
2. 等待显示“就绪”，输入文字，点击“生成”。可以取消生成，或在完成后点击“播放”和“保存 WAV”。
3. 需要其他软件调用时，勾选“本地 HTTP 服务”。默认端口 9880，退出应用即关闭服务。GUI 和 HTTP 共用一个模型实例。[HTTP 接口和 PowerShell 示例](docs/HTTP.md)
4. 已有获授权、与本版兼容的固定音色包时，关闭 HTTP，点击“更换音色…”，选择包内的 `files.json`。应用在本次会话使用所选音色；重新启动会载入随程序安装的默认音色。获取音色包时请核实权重和参考录音各自的许可。[音色包制作](docs/BUILD.md)
5. 如需卸载，运行安装目录内的 `Uninstall.exe`。已有目录中的导出 WAV 可保留。升级时请选择新的空目录。

已测环境为 Windows 11 x64、Core Ultra 5 125H、Intel Arc 集显和 AI Boost NPU。普通请求依次使用 NPU 编码文本、GPU 编码语义、CPU 自回归解码和生成波形。需要排查设备问题时，可启动 `EasyManbo.exe --cpu`。终端用户无需 Python、PyTorch、CUDA 或开发工具。

## 本地构建产物

| 文件 | 下载大小 | 安装或解压后 |
| --- | ---: | ---: |
| EasyManbo-Setup.exe | 809,119,037 字节 | 945,428,962 字节，含卸载器 |
| EasyManbo.zip | 810,946,471 字节 | 945,371,931 字节 |
| EasyManbo-v2-Compact.zip（实验版） | 472,576,270 字节 | 590,494,799 字节 |

保守版是默认选择。压缩版通过了数值门槛和实际设备推理，但三句中文测试中的转录误差较多。实验版也可作为本地音色数据，由新版应用通过“更换音色…”载入。三句测试不足以确认听感、音色相似度或所有中文发音。

[复现命令](docs/BUILD.md) · [实测结果和文件哈希](worklog/EXPERIMENTS.md) · [权重与授权来源](worklog/DECISIONS.md) · [当前状态](worklog/STATE.md)
