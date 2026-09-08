---
name: research-experiment-reconcile
description: 对齐科研实验的当前状态、历史计划、OpenSpec、结果、ADR 和 GitBook 导航，显式解决冲突并为下一轮规划留下唯一入口。
---

# Research Experiment Reconcile

这是 `research-experiment-loop` 的收束关口。读取 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)、[state-machine.md](../research-experiment-loop/references/state-machine.md) 和 [scenario-matrix.md](../research-experiment-loop/references/scenario-matrix.md)。

- 比较 CURRENT、ACTIVE_PLAN、PROGRESS、OpenSpec status、findings、experiment log、ADR、Git tracking 和 SUMMARY；保留旧事实，新增带时间戳的 reconciliation 记录。
- 只有 `CURRENT.md` 的顶部 canonical block 定义当前判决和唯一下一动作；旧计划、旧 ADR 或旧 execution plan 必须标记 `superseded` / `historical`，不能继续作为 active。
- 根据结果选择更新现有 ADR、创建新 ADR 或将 ADR 标为 superseded；不要为可逆的小实现细节创建 ADR。
- 检查 ACTIVE_PLAN 中每个条目对应的 OpenSpec change 和 PROGRESS run，completed 计划必须有实际存在的 findings/repro review。运行 `python scripts/ops/validate_research_loop.py`；跨 checkout 交接再加 `--handoff`，显示未追踪文件并记录提交/传输状态，不擅自提交无关改动。
- 收束后只留下一个可执行的 `current_next_action`；若没有合法下一实验，写 `no_active_plan`，等待下一次 plan/grill。
