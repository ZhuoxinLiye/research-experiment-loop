---
name: handoff
description: 在不同对话、AI 客户端或执行主机之间交接长周期科研任务。把研究状态、运行中的实验、证据路径和下一动作写入可版本化 Markdown，并从交接包恢复继续推进；不用于普通短任务的上下文转述。
---

# Research Handoff

把对话当作临时工作台，把仓库中的交接包当作跨对话的科研记忆。这个
skill 用于实验运行数小时或数天、需要换 Codex/ChatGPT/Claude 对话、切换
GPU 主机，或接近当前对话上下文上限的情况。

## 选择模式

- 用户说“交接、暂停、下个对话继续、保存当前进展”时，执行 **prepare**。
- 用户说“继续、恢复、从上次状态开始”时，执行 **resume**。
- 长实验仍在运行、但需要留下中途状态时，执行 **checkpoint**。
- 用户要求核对交接包是否仍然可信时，执行 **reconcile**。
- 没有明确模式时，根据仓库状态推断：已有 active/paused 包则 resume；有正在运行
  的实验则 checkpoint；否则 prepare。

## 持久化位置

交接包放在 `docs/handoffs/<stable-slug>.md`。同一个研究任务持续更新同一个
文件，不按每条消息创建文件。`stable-slug` 应包含方法或实验主线，例如
`rcd-g1-matched-domain`、`e21-cross-layer-prominence`。

交接包必须是普通 Markdown，能被 GitBook、GitHub/GitLab、ChatGPT、Claude、
Codex 和其他 AI 客户端直接读取。格式见
[references/packet-template.md](references/packet-template.md)。

## Prepare / checkpoint

1. 先读取事实源：`docs/research/CURRENT.md`、相关 `docs/adr/`、冻结协议、
   findings/report、`experiment_logs/experiment.md`，以及当前任务链接的代码和
   原始产物。检查 `git status`、当前 commit；长任务需要检查进程、GPU、日志和
   输出目录。
2. 更新或创建交接包，明确区分：
   - **observed**：已经由代码、日志或结果文件观察到的事实；
   - **inferred**：基于事实的解释；
   - **planned**：尚未执行的下一步。
3. 写入研究问题、当前判决、冻结的模型/数据/预算/seed/层位/参数、已完成和未
   完成的实验、准确的证据路径、运行中进程、阻塞点、决策规则，以及下一位 agent
   应执行的最小下一动作。不要把“计划”写成“结果”。
4. 对运行中的任务记录 PID（若有）、完整启动命令、工作目录、GPU/主机、日志路径、
   产物路径、最近一次进度和可恢复方式；不要因为交接而停止或重复启动它。
5. 末尾生成一段可复制的 `Resume prompt`，让新对话只需读取交接包和所列事实源即可
   开始工作。交接包更新后运行：

   ```bash
   python scripts/gitbook/generate_navigation.py
   python scripts/gitbook/generate_navigation.py --check
   ```

   若本轮写入或修改了 `experiment_logs/` 下的结果文件，再运行仓库要求的 hook：

   ```bash
   python scripts/hooks/experiment_log_hook.py --from-hook --agent <client>

   仅在目标仓库提供该 hook 时执行；没有 hook 时，在 run report 中记录结果索引即可。
   ```

## Resume

本仓库的项目状态还应核对 `docs/research/ACTIVE_PLAN.md`、`PROGRESS.md` 和对应 OpenSpec
change。设计确认、协议 hash、执行授权和 run 状态各自保留；运行中的任务恢复不要求
重新变成 frozen 或重复批准。`design_only` 只恢复设计。只读恢复检查发现冲突时先报告，
获得状态维护范围的任务再更新。文档更新后运行 `python scripts/ops/validate_research_loop.py`；
跨 checkout 交接可加 `--handoff` 检查 Git tracking，另记录 commit/发布是否已完成。

1. 在 `docs/handoffs/` 中找到与当前任务匹配且状态为 `active`、`paused` 或
   `blocked` 的包；先读它，再读包中链接的 `CURRENT.md`、协议、findings 和实验
   记录。不要只依据上一段聊天摘要恢复。
2. 核对包中的 commit、文件路径、运行状态和产物是否仍存在。若工作区或实验状态
   已变化，在包中增加一条 reconciliation 记录，保留旧事实和新事实，不静默改写
   历史结论。
3. 从 `Next action` 开始，只推进一个可验证的动作；保持交接包中冻结的实验语义、
   对照和判决规则。需要改变协议时，先记录改变原因和影响范围。
4. 完成动作后立即更新包的状态、证据链接、结果分支和下一动作。结果写入
   `experiment_logs/` 时遵循仓库 hook；写入 `docs/` 后重新生成 GitBook 导航。

## Reconcile

用于新对话接手后、执行前的快速审计。比较交接包与当前仓库、进程、日志和结果：
哪些仍成立、哪些已完成、哪些被替代、哪些仍开放。只修正交接包中可由仓库证据
支持的部分，并保留时间戳和变更理由。

## 跨客户端约定

- 私有 Git 仓库是实时事实源；GitBook 是可搜索的发布层，可能比本地 checkout
  滞后一个 commit/publish 周期。
- ChatGPT 的 GitBook app 或 GitBook published-docs MCP 适合检索已发布文档；新
  对话开始时仍应以交接包和本地/远程 Git 的最新 commit 核对运行状态。
- Codex Desktop 的原生 thread handoff（如果当前客户端提供）只是移动对话或
  worktree 的传输手段，不替代 `docs/handoffs/` 中的科研状态包。交接包才是可被
  不同 AI 客户端共同读取的来源。
- 不依赖隐藏的模型记忆、单一聊天 ID 或本机临时目录；每个关键判断都指向稳定的
  Markdown、代码、日志或结果路径。
