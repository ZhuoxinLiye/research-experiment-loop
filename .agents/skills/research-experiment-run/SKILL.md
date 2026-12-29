---
name: research-experiment-run
description: 启动已授权实验，或按原协议核验并恢复已有运行。
---

# Research Experiment Run

这是 `research-experiment-loop` 的执行关口。`init`/`exec`/`checkpoint` 做什么、preflight 查什么，见 [execution-and-reproducibility.md](../research-experiment-loop/references/execution-and-reproducibility.md)。

- 新启动只接受 ACTIVE_PLAN 条目已 `frozen`、登记校验通过且已授权执行的计划；恢复 `active` 计划时先核对进程、partial 产物与授权范围，不重复批准或重复启动。
- 先做 preflight 和 cheapest kill；资源不可用时记录 `blocked`，不抢占外部进程。
- 建立运行身份：`python3 scripts/ops/research_run_support.py init --run <运行目录> --change <登记 ID> --config <配置> --source <源码>… -- <完整命令>`。
- 启动用 `research_run_support.py exec --run <运行目录>`，不直接启动登记的命令；需要脱离终端时把整条 `exec` 交给 nohup、tmux 或调度器。续跑用 `exec --resume`，完成的产物不重复启动。
- 进度和故障用 `research_run_support.py checkpoint --run <运行目录> --status <状态> --progress "…" --next "…"` 记录。“需要处理”里列出“记录为 running 但进程已不在”的运行时，先看日志和产物再 `checkpoint`，不凭印象补状态。
- 执行结束转入 `research-experiment-review`，不在本关解释结果。
