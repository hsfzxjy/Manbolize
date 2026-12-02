# Intel AI PC TTS — Astra startup kit

这是一个供 Astra/Codex 自主开发的启动仓库，**不是已经实现的 TTS 软件**。项目暂用 Intel AI PC TTS 作为描述性名称；正式名称可由执行模型选择一个中性名称，不使用 Intel 官方产品标识。

## 启动

1. 将本目录解压到一个新的本地项目目录，最好位于具有目标 Intel Core Ultra GPU/NPU 的 Windows 机器上。
2. 在该目录打开 Codex / Astra，允许其读取项目、执行本地构建和测试以及获取合法公开的依赖。按正常权限流程处理需要确认的操作；不需要预先安装整套 Python AI 环境。
3. 将 `LAUNCH.md` 中的启动指令发送给 Astra。使用可用的最高推理档位，由它自主推进，不必把每个 milestone 单独发送。
4. 若遇到限额、compact 或 session 中断，恢复时发送：`Continue from AGENTS.md and worklog/STATE.md. Verify the current checkout and resume the next highest-priority work item. Do not repeat completed experiments without a reason.`

`AGENTS.md` 是长期执行约束；`docs/MISSION.md` 是产品契约；`docs/ROADMAP.md` 给出开发路线及验收条件；`docs/BENCHMARK.md` 给出优化与量化方法；`docs/HTTP.md` 给出最小 API 契约；`worklog/` 是可恢复的工作记忆。启动后执行模型应按实际情况补充或修订技术决策，不要把候选路线误当成已经验证的结果。

本包不包含模型权重、音色样本、二进制程序或第三方依赖。硬件、模型版本、许可、性能与体积均待验证。若没有实际 GPU/NPU，允许在 CPU 上建立产品闭环，但不得标记异构验收通过。

限额恢复后可能需要手动发出 Continue；启动包不能改变平台限额或保证持续运行 30 小时。
