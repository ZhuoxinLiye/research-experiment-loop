---
name: research-experiment-register
description: 登记、校验或冻结已设计的实验协议（OpenSpec 或轻量登记）。
---

# Research Experiment Register

这是 `research-experiment-loop` 的登记和冻结关口。登记方式由项目配置决定（`research_context.py` 输出的“登记”一项）；两种方式的创建、校验命令和必需文件见 [openspec-contract.md](../research-experiment-loop/references/openspec-contract.md)。

- 设计稳定即可登记，即使用户要求 `design_only`；只是不授权执行。
- 按合同写 proposal、至少一个 spec delta、design、tasks；登记 ID 与 ACTIVE_PLAN、PROGRESS、manifest 互相引用。校验通过只表示结构有效，未决科学问题保持原样。
- 纳入计划索引用命令，不手写条目：`research_state.py add <id>`（合同未填完时加 `--status openspec_proposed`；草稿条目转来时用 `research_state.py stage <id> <状态> --change <登记 ID>`）。
- 用户已确认设计且没有未决问题时冻结。先把用户确认设计的原话和日期存进仓库里的文件，再运行：

  ```bash
  python3 scripts/ops/research_state.py freeze <id> --decision <文件#锚点> <文献关参数>
  ```

  项目开着文献关时，文献关参数三选一（何时算方向转变见 [research-grill](../research-grill/SKILL.md#方向转变先过文献关)）：
  - `--literature docs/literature/syntheses/<综述>.md`：方向转变，已调研。综述要通过 `scripts/literature/check_synthesis.py`，设计的“先例”一节链接它并写明因此做的修改。
  - `--literature-skipped <文件#锚点>`：方向转变，用户决定跳过。文件里有用户原话和日期，“先例”一节标“文献未核查”。
  - `--same-direction-as <此前的计划 ID | DIRECTION>`：没有改变方向。被沿用的计划或方向页必须已有文献依据或跳过决定，否则命令拒绝。

  三者都给不出时：可以登记，不冻结，回到 plan/grill 补做。
- 运行授权是另一个事件：`research_state.py authorize <id> --decision <文件#锚点>`。冻结不自动授予执行权。授权已在前文给出时把原话存档后直接引用，不重复问。
- 冻结后改假设、比较臂、指标或数据口径都回到 plan/grill。用户批准的修改存档后用 `research_state.py amend <id> --decision <文件#锚点>` 重新冻结，已有运行不因此失效。
