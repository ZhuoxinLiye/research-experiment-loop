---
name: research-experiment-reconcile
description: 对齐研究索引、证据和决策，解决状态冲突。
---

# Research Experiment Reconcile

这是 `research-experiment-loop` 的收束关口。各页由谁写、正文怎么写见 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)，命令见 [state-machine.md](../research-experiment-loop/references/state-machine.md#事件与命令)。

- 先运行 `python3 scripts/ops/research_context.py --pending` 看清单，再比较 CURRENT、ACTIVE_PLAN、PROGRESS、登记状态、findings、experiment log、ADR、Git tracking 和导航（启用时）。
- 各页顶部重复的字段由脚本推导：对不上时运行 `research_state.py sync`（`--check` 只报告）。它修不了的冲突才需要判断，例如运行索引与 manifest 不一致、证据文件缺失。
- 当前判决和下一动作只在 CURRENT 顶部，用 `focus`、`next`、`block`/`unblock` 修改；旧计划、旧 ADR 标 `superseded`/`historical`，被替代或放弃的计划用 `research_state.py close`。
- 改写 CURRENT 正文前确认旧文字里的事实在运行报告、决定记录、ADR 或归档里已有出处，没有的先补上；正文过长时 `rotate CURRENT`。
- 主张和方向对齐之后，已结束的计划 `research_state.py archive --finished`。
- 改动 `DIRECTION.md` 后运行 `research_state.py direction`；属于方向转变而还没查文献时，先按 [research-grill](../research-grill/SKILL.md#方向转变先过文献关) 补查，再写进去。
- 按结果更新、新建或 supersede ADR；可逆的小实现细节不建 ADR。
- completed 计划必须有实际存在的 findings 和复现记录。运行 `scripts/ops/check_research_docs.py`；跨 checkout 交接再加 `--handoff`，不擅自提交无关改动。
- 收束后只留下一个可执行的 `current_next_action`，最后再运行一次 `research_context.py --pending` 确认没有剩余事项。
