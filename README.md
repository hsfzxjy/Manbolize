# EasyManbo · Windows 本地语音

EasyManbo 在本机将中文朗读为 32 kHz 单声道 WAV。预览版使用 GPT-SoVITS v2 通用权重和本项目生成的合成参考音色。曼波角色模型及录音的使用、转换和再分发授权尚待核实，预览版只提供测试音色。

## 开始使用

1. 在 `dist` 中双击 `EasyManbo-Preview-Setup.exe`，选择空目录，完成后打开应用。便携版可解压 `EasyManbo-Preview.zip`，双击其中的 `EasyManbo.exe`。两者均包含运行库和模型，可离线使用。
2. 等待状态栏显示就绪，输入文字，点击“生成”。点击“播放”试听，或“保存 WAV”导出。生成期间可以取消。
3. 如需给其他本地软件调用，勾选“本地 HTTP 服务”。默认端口 9880，退出应用即关闭服务。GUI 和 HTTP 共用一个模型实例。见 [HTTP 接口](docs/HTTP.md)。
4. 卸载时运行安装目录里的 `Uninstall.exe`。升级可装入新的空目录。卸载测试中，用户导出的 WAV 得以保留。

已测环境为 Windows 11 x64、Core Ultra 5 125H、Intel Arc 集显和 AI Boost NPU。文本编码在 NPU 上运行，语义编码在 GPU 上运行，自回归解码和波形生成在 CPU 上运行。首次载入约需半分钟。需要排查设备问题时可使用 `EasyManbo.exe --cpu`。终端用户无需安装 Python、PyTorch、CUDA 或开发工具。

## 文件与质量

| 版本 | 下载字节 | 用途 |
| --- | ---: | --- |
| Preview 安装程序 | 815,452,144 | 已测试安装、生成、导出及卸载。安装含卸载器共 955,138,381 字节 |
| Preview 便携 ZIP | 817,491,079 | 与安装版逐个校验 48 个文件 |
| Preview-W8 便携 ZIP | 536,547,003 | 实验版本，文本编码器权重压缩。解压后 656,571,733 字节 |

保守版和 W8 在三条中文测试句上均生成有效音频，真实设备计数器有增长。W8 达到文本特征误差门槛。人工听感、角色相似度和全新 Windows 系统验证仍待完成。原始权重、工作区缓存和开发用转录模型均不随发行包分发。

[开发和复现](docs/BUILD.md) · [实验结果](worklog/EXPERIMENTS.md) · [授权和来源](worklog/DECISIONS.md) · [开发状态](worklog/STATE.md)
