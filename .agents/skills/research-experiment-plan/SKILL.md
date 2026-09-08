---
name: research-experiment-plan
description: 在本仓库规划新科研实验；先审计当前研究状态和 ADR，再调用 research-grill 或 grill-with-docs 追问并形成可证伪的设计。默认只设计，不执行。
---

# Research Experiment Plan

这是 `research-experiment-loop` 的规划关口。读取其 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)、[state-machine.md](../research-experiment-loop/references/state-machine.md) 和 [scenario-matrix.md](../research-experiment-loop/references/scenario-matrix.md)。

1. 读取当前四件套、相关 ADR、冻结协议、结果索引、实际实现和 Git 状态。
2. 先读取 `.claude/skills/grill-with-docs/SKILL.md` 及它引用的 grilling/domain-modeling，用 `.agents/skills/research-grill` 执行同一设计树的事实核对、追问和文档沉淀。不能调用 Claude 原生命令时直接履行文件指令，不声称工具已运行。不要把可由仓库核对的事实问给用户；已有用户答案不重复询问。
3. 设计草稿写入稳定的日期协议文件，ACTIVE_PLAN 索引它。设计稳定后交给 register，将具体合同移交 OpenSpec；历史协议保留来源链接，避免两份独立维护。
4. 若用户没有批准执行，保持 `design_only` 或 `awaiting_user`；仍可完成 OpenSpec 登记和文档校验。不要初始化 run、占用 GPU 或写结果。

规划完成后交给 `research-experiment-register`。执行授权可能来自已有消息；不要因切换 skill 再次要求批准。保存用户原话/日期和未决问题，不能捏造已完成的 grill 轮次。
