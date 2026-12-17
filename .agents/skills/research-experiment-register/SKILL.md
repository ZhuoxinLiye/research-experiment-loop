---
name: research-experiment-register
description: 登记、校验或冻结已设计的实验协议（OpenSpec 或轻量登记）。
---

# Research Experiment Register

这是 `research-experiment-loop` 的注册和冻结关口。先读取 [openspec-contract.md](../research-experiment-loop/references/openspec-contract.md) 与 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)。登记方式由项目配置决定（`research_context.py` 输出的“登记”一项）：OpenSpec 方式用 OpenSpec CLI，轻量方式用本套件的模板和内置检查；两种方式的目录结构、状态和字段相同。

- 设计稳定即可以登记，即使用户明确要求 `design_only`；只有执行授权缺失时才保持 `execution_authorized: false`，不能因此丢失协议记录。
- OpenSpec 方式：首次使用在仓库根目录运行 `openspec init --tools <客户端>`，然后运行 `openspec new change <stable-slug> --schema spec-driven`；change 创建后分别读取 `openspec instructions <artifact> --change <id>`，artifact 为 proposal、specs、design、tasks。轻量方式：运行 `python3 scripts/ops/research_register.py new <stable-slug>`，按生成的四份模板填写，不留未填的占位。
- 按 schema 写 proposal、至少一个 `specs/<capability>/spec.md` delta、design、tasks 和必要的 observation/result；登记 ID 与 ACTIVE_PLAN、PROGRESS、manifest 互相引用。
- OpenSpec 方式运行 `openspec status --change <id> --json` 和 `openspec validate <id> --type change --strict --no-interactive`；轻量方式运行 `python3 scripts/ops/research_register.py check <id>`。校验通过只表示文档结构有效，未决科学问题保持原样。
- 纳入计划索引用命令，不手写索引条目：`python3 scripts/ops/research_state.py add <id>`（合同还没填完时加 `--status openspec_proposed`；由草稿条目转来时用 `research_state.py stage <id> <状态> --change <登记 ID>`）。命令会核对登记、写入条目并同步三张状态页。设计阶段之间的移动用 `research_state.py stage <id> <状态>`。
- 用户已确认设计且没有未决问题时冻结。先把用户确认设计的原话和日期存进仓库里的文件，再运行：

  ```bash
  python3 scripts/ops/research_state.py freeze <id> --decision <文件#锚点> <文献关参数>
  ```

  命令计算协议哈希，写入 `design_confirmed`、`protocol_frozen`、`design_decision_ref` 和 `protocol_sha256`，并把状态设为 `frozen`。项目开着文献关时，文献关参数三选一（判定见 [research-grill](../research-grill/SKILL.md#方向转变先过文献关)）：
  - `--literature docs/literature/syntheses/<综述>.md`：方向转变，已调研。综述要通过 `scripts/literature/check_synthesis.py`，设计的“先例”一节要链接它并写明设计因此做的修改。
  - `--literature-skipped <文件#锚点>`：方向转变，用户决定跳过。文件里有用户原话和日期，设计的“先例”一节标“文献未核查”。
  - `--same-direction-as <此前的计划 ID | DIRECTION>`：没有改变方向。被沿用的计划或方向页必须已有文献依据或用户的跳过决定，否则命令拒绝。

  三者都给不出时视为有未决问题：可以登记，不冻结，回到 plan/grill 补做。
- 运行授权是另一个事件：`python3 scripts/ops/research_state.py authorize <id> --decision <文件#锚点>`。冻结不要求新授予执行权，也不自动授予执行权。授权已在前文给出时把那段原话存档后直接引用，不重复问。
- 冻结后只允许按变更记录修改；任何假设、比较臂、指标或数据口径改变都回到 plan/grill，不能在运行中悄悄改协议。用户批准的协议修改存档后运行 `research_state.py amend <id> --decision <文件#锚点>` 重新冻结，旧哈希保留在条目里，已有的运行不因此失效。
