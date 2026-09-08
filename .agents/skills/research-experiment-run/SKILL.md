---
name: research-experiment-run
description: 执行已由 OpenSpec 验证并冻结的科研实验，维护可恢复进度、运行身份和交接包；处理资源不足、中断、OOM 与 partial output。
---

# Research Experiment Run

这是 `research-experiment-loop` 的执行关口。先读取 [execution-and-reproducibility.md](../research-experiment-loop/references/execution-and-reproducibility.md) 和仓库的 [handoff](../handoff/SKILL.md)。

- 新启动仅接受 ACTIVE_PLAN 对应条目 `status: frozen`、OpenSpec validate 通过且已有执行授权的任务；恢复 `active` 计划时先 reconcile 进程、partial 产物与授权范围，不能因为状态不再是 frozen 而重复批准或重复启动。
- 先做 preflight、cheapest kill、数据键/行数/padding/参数生效和 GPU/CPU 资源检查；资源不可用时记录 `blocked`，不抢占外部进程。
- 启动前在 manifest 写入完整命令、cwd、host/GPU、commit、config/data/env identity、源码快照和日志路径；PROGRESS 只记录 manifest 链接、状态和下一动作。PID 启动后立即补录，记录启动时间以防 PID 重用。
- 运行中按 checkpoint 更新最近可验证进度、产物、恢复命令和错误。中断或 partial output 保留并分类，恢复前先判断是否可安全续跑；完成产物不得重复启动。
- 结果文件写入 `experiment_logs/` 后运行 AGENTS.md 要求的实验日志 hook。执行结束转入 `research-experiment-review`，不要在本关解释结果。
