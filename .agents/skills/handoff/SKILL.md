---
name: handoff
description: 在不同对话、AI 客户端或执行主机之间交接长周期科研任务。把研究状态、运行中的实验、证据路径和下一动作写入可版本化 Markdown，并从交接包恢复继续推进；不用于普通短任务的上下文转述。
---

# Research Handoff

把对话当作临时工作台，把仓库中的交接包当作跨对话的科研记忆。用于实验运行数小时或数天、需要换对话或客户端、切换 GPU 主机，或接近当前对话上下文上限的情况。

## 选择模式

- 用户说“交接、暂停、下个对话继续、保存当前进展”时，执行 **prepare**。
- 用户说“继续、恢复、从上次状态开始”时，执行 **resume**。
- 长实验仍在运行、但需要留下中途状态时，执行 **checkpoint**。
- 用户要求核对交接包是否仍然可信时，执行 **reconcile**。
- 没有明确模式时：已有 active/paused 包则 resume；有正在运行的实验则 checkpoint；否则 prepare。

## 持久化位置

交接包放在 `docs/handoffs/<实验ID>.md`，文件名与 `ACTIVE_PLAN.md` 中的实验 ID 一致，`research_context.py` 才能找到它。同一个实验持续更新同一个文件，不按每条消息新建。交接包是普通 Markdown，格式见 [references/packet-template.md](references/packet-template.md)。

## Prepare / checkpoint

1. 先读取事实源：`docs/research/CURRENT.md`、相关 `docs/adr/`、冻结协议、findings/report、`experiment_logs/experiment.md`，以及当前任务链接的代码和原始产物。检查 `git status`、当前 commit；长任务需要检查进程、GPU、日志和输出目录。
2. 更新或创建交接包，区分 **observed**（代码、日志或结果文件观察到的事实）、**inferred**（基于事实的解释）和 **planned**（尚未执行的下一步）。
3. 按模板填写，不要把计划写成结果。
4. 对运行中的任务记录 PID（若有）、完整启动命令、工作目录、GPU/主机、日志路径、产物路径、最近一次进度和可恢复方式；不要因为交接而停止或重复启动它。
5. 末尾生成一段可复制的 `Resume prompt`，让新对话只需读取交接包和所列事实源即可开始工作。启用 GitBook 导航时运行 `python3 scripts/gitbook/generate_navigation.py` 并加 `--check` 核对；改了 `experiment_logs/` 下的结果文件且启用了实验日志钩子时，按 `AGENTS.md`“实验日志”一节运行钩子。

## Resume

先运行 `python3 scripts/ops/research_context.py`。用户指定实验时加 `--experiment 实验ID`。命令按需列出协议、授权、manifest 或交接入口；没有运行记录时从设计或当前决定继续。

- 问进度时给出最近核验时间、阻塞和下一动作。执行前核对相应协议、实际进程或待回传材料，沿用原授权范围；`design_only` 只恢复设计。
- 发现来源冲突时核对证据，保留前后版本及变更理由，再更新相应 owner。跨 checkout 交接另查 Git tracking、commit 与实际传输。
- 要追查旧判断时使用 `--history 关键词` 打开相应 ADR、复核结果或归档。历史恢复命令须以当前协议及最新运行身份复核。

## Reconcile

用于新对话接手后、执行前的快速审计。比较交接包与当前仓库、进程、日志和结果：哪些仍成立、哪些已完成、哪些被替代、哪些仍开放。只修正交接包中可由仓库证据支持的部分，并保留时间戳和变更理由。

## 跨客户端约定

不依赖隐藏的模型记忆、聊天 ID 或本机临时目录；每个关键判断都指向仓库中的路径。
