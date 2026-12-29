---
name: research-experiment-plan
description: 把新的科研问题打磨成可证伪的实验草案。
---

# Research Experiment Plan

先定位当前研究问题、相关方向与已有证据。查旧实验时同时考虑被否证、局部有效、无效和已被取代的结果，并跟进后续独立验证。

1. 按 [research-grill](../research-grill/SKILL.md) 的设计树核对事实、追问关键取舍，覆盖反证、对照、比较方式、混杂、先例和最低成本检验。设计围绕一个主比较；混杂按其中的分诊规则处理：只为单独就可能翻转主判决的混杂加控制，除主比较外默认最多 1 个控制条件，再多先问用户；其余各写一行，标“已知、暂不控制”，不为它们派生消融实验。沿用已有决定。问题本身是新方向或改变了方向时，先按其中“方向转变先过文献关”派发文献检索；检索回来之前形成的判断只算初步看法，不写进草案的结论。
2. 需要记录长期决定或统一术语时，使用 [grill-with-docs](../grill-with-docs/SKILL.md) 对应的记录格式。
3. 设计草稿写入稳定的日期协议文件，用 `python3 scripts/ops/research_state.py add <id> --draft <草稿文件>` 纳入 ACTIVE_PLAN。设计稳定后交给 register，将具体合同移交登记目录；历史协议保留来源链接，避免两份独立维护。
4. 若用户没有批准执行，保持 `design_only` 或 `awaiting_user`；仍可完成登记和文档校验。不要初始化 run、占用 GPU 或写结果。

规划完成后交给 `research-experiment-register`。执行授权可能来自已有消息；不要因切换 skill 再次要求批准。保存用户原话/日期和未决问题，不能捏造已完成的 grill 轮次。
