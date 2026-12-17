---
name: research-experiment-loop
description: 为科研任务选择规划、登记、运行、复核或状态对齐入口。
---

# Research Experiment Loop

新会话先在仓库根运行 `python3 scripts/ops/research_context.py`，读取项目配置、当前焦点的最近记录、下一动作和证据路径。输出末尾的“需要处理”是上次没做完的事（没记结束的运行、没复核的计划、对不上的文档），先处理它。它提示尚未初始化时先走 [init](../research-init/SKILL.md)。指定另一项实验时按其 ID 定位；`--plans` 列出活动索引里的全部计划。根据本次请求打开一个入口。

| 本次动作 | 对应流程 |
| --- | --- |
| 首次安装、接管已有项目或修改项目配置 | [init](../research-init/SKILL.md) |
| 提出、讨论或改变研究方向，包括用户临时的想法和结果出来后的转向、停止、重开 | [research-grill](../research-grill/SKILL.md#方向转变先过文献关)：先派发文献检索，检索回来之前只给初步看法 |
| 从问题形成实验草案 | [plan](../research-experiment-plan/SKILL.md) |
| 登记、校验或冻结协议 | [register](../research-experiment-register/SKILL.md) |
| 启动、续跑或处理运行故障 | [run](../research-experiment-run/SKILL.md) |
| 切换会话、交接或检查恢复点 | [handoff](../handoff/SKILL.md#resume) |
| 核验产物和复现记录 | [review](../research-experiment-review/SKILL.md) |
| 整理当前判决、主张或修复冲突 | [reconcile](../research-experiment-reconcile/SKILL.md) |

新实验在测量前登记、冻结并核对执行授权。`design_only` 仅推进设计。既有历史结果保留原协议身份，事后登记标明 retrospective。只读报告直接引用已有证据。

查相关历史先例用 `python3 scripts/ops/research_context.py --history 关键词`。文献核查走 [主张与证据](../research-literature-claims/SKILL.md)，逐段带读走 [精读](../research-close-reading/SKILL.md)。

## 改状态用命令

状态页顶部的字段不手写。计划的每个事件对应 `python3 scripts/ops/research_state.py` 的一条命令，运行由 `python3 scripts/ops/research_run_support.py` 建立、启动和记录进度；命令同步各页并重新校验，校验不过就撤回。各入口的技能写明自己用哪几条，全表见[状态机](references/state-machine.md#事件与命令)。命令只记录已经发生的决定：冻结、授权和修改协议都要给出保存了用户原话的文件。

状态页的正文写现在成立的内容，新情况替换旧文字，不在末尾追加带日期的记录；过程和细节留在运行报告、决定记录和归档里。页面过长时校验命令会提示，按[文档契约](references/document-contracts.md#页面长度)处理。

## 收尾

结束一轮工作前运行 `python3 scripts/ops/research_context.py --pending`，输出“无”才算收尾；有剩余事项时处理掉，或向用户说明为什么留着。项目启用了实验日志钩子时，结果产物写入后执行钩子命令（用 `exec` 启动的运行结束时会自动执行）。校验命令和钩子命令以 `research_context.py` 输出的为准，来源是[文档契约](references/document-contracts.md)中的项目配置 `docs/research/PROFILE.md`。字段或状态有歧义时查[文档契约](references/document-contracts.md)与[状态机](references/state-machine.md)。
