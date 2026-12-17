---
name: research-experiment-reconcile
description: 对齐研究索引、证据和决策，解决状态冲突。
---

# Research Experiment Reconcile

这是 `research-experiment-loop` 的收束关口。读取 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)、[state-machine.md](../research-experiment-loop/references/state-machine.md) 和 [scenario-matrix.md](../research-experiment-loop/references/scenario-matrix.md)。

- 先运行 `python3 scripts/ops/research_context.py --pending` 看清单，再比较 CURRENT、ACTIVE_PLAN、PROGRESS、登记状态、findings、experiment log、ADR、Git tracking 和导航（启用时）。
- 各页顶部互相重复的字段由脚本推导：手改之后或发现对不上时运行 `python3 scripts/ops/research_state.py sync`（`sync --check` 只报告不修改）。它修不了的冲突才需要判断，例如运行索引与 manifest 不一致、证据文件缺失。
- 只有 `CURRENT.md` 的顶部 canonical block 定义当前判决和唯一下一动作，用 `research_state.py focus <id>`、`next "…"`、`block "…"` / `unblock` 修改；旧计划、旧 ADR 或旧 execution plan 必须标记 `superseded` / `historical`，不能继续作为 active。被替代或放弃的计划用 `research_state.py close <id> --as superseded|abandoned --note "…"`。
- `CURRENT.md` 的正文写现在成立的内容：新的对齐结果替换上一次的，不在末尾追加带日期的记录。旧事实不删除，但它的出处应当是运行报告、决定记录、ADR 或归档；替换前确认旧文字里的事实在那些地方已有记录，没有的先补上。正文超出预算时运行 `research_state.py rotate CURRENT`，旧正文原样移入 `docs/research/history/`，然后重写。
- 已完成、被替代或放弃的计划，在主张和方向对齐之后移出活动索引：`research_state.py archive <id>…` 或 `archive --finished`。计划条目和它的运行记录原样进入 `ARCHIVE.md`，`research_context.py --experiment <id>` 仍能查到。
- 改动 `DIRECTION.md` 后运行 `research_state.py direction`，说明改动的文献依据；属于方向转变而还没查文献时，先按 [research-grill](../research-grill/SKILL.md#方向转变先过文献关) 补查，不把结论先写进去。
- 根据结果选择更新现有 ADR、创建新 ADR 或将 ADR 标为 superseded；不要为可逆的小实现细节创建 ADR。
- 检查 ACTIVE_PLAN 中每个条目对应的登记（change）和 PROGRESS run，completed 计划必须有实际存在的 findings/repro review。运行项目的校验命令（`scripts/ops/check_research_docs.py`）；跨 checkout 交接再加 `--handoff`，显示未追踪文件并记录提交/传输状态，不擅自提交无关改动。
- 收束后只留下一个可执行的 `current_next_action`；活动索引为空时状态自动成为 `no_active_plan`，等待下一次 plan/grill。最后再运行一次 `research_context.py --pending`，确认没有剩余事项。
