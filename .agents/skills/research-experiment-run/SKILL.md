---
name: research-experiment-run
description: 启动已授权实验，或按原协议核验并恢复已有运行。
---

# Research Experiment Run

这是 `research-experiment-loop` 的执行关口。先读取 [execution-and-reproducibility.md](../research-experiment-loop/references/execution-and-reproducibility.md) 和仓库的 [handoff](../handoff/SKILL.md)。

- 新启动仅接受 ACTIVE_PLAN 对应条目 `status: frozen`、登记校验通过且已有执行授权的任务；恢复 `active` 计划时先 reconcile 进程、partial 产物与授权范围，不能因为状态不再是 frozen 而重复批准或重复启动。
- 先做 preflight、cheapest kill、数据键/行数/padding/参数生效和 GPU/CPU 资源检查；资源不可用时记录 `blocked`，不抢占外部进程。
- 建立运行身份：`python3 scripts/ops/research_run_support.py init --run <运行目录> --change <登记 ID> --config <配置> --source <源码>… -- <完整命令>`。它在 manifest 写入完整命令、cwd、host/GPU、commit、config/data/env identity、源码快照和日志路径，并把运行记入运行索引；计划未冻结或未授权时拒绝。
- 启动用 `python3 scripts/ops/research_run_support.py exec --run <运行目录>`，不要直接启动登记的命令。`exec` 先核对源码、配置和授权没有变，在命令开始前记录 PID 和启动时间，进程结束时记录退出状态（退出码 0 记为 `completed`，非 0 记为 `interrupted`；运行脚本自己写了结束状态时以脚本为准），然后重新校验文档，启用日志钩子时一并执行。需要脱离终端时，把整条 `exec` 命令交给 nohup、tmux 或调度器；这样即使没有代理在场，运行结束时状态也会被记下。
- 运行中的进度用 `research_run_support.py checkpoint --run <运行目录> --status <状态> --progress "…" --next "…"` 记录，它同步运行索引、计划状态和首页。中断或 partial output 保留并分类，恢复前先判断是否可安全续跑，续跑用 `exec --run <运行目录> --resume`；完成产物不得重复启动。
- 会话开始时 `research_context.py` 的“需要处理”若列出“记录为 running 但进程已不在”的运行，先看日志，再用 `checkpoint` 记为 `completed`、`interrupted` 或 `invalid`，不凭印象补状态。
- 执行结束转入 `research-experiment-review`，不要在本关解释结果。
