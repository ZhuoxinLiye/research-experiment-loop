---
name: research-experiment-review
description: 复核运行产物与复现证据，记录结果及其适用范围。
---

# Research Experiment Review

这是 `research-experiment-loop` 的结果关口。读取 [execution-and-reproducibility.md](../research-experiment-loop/references/execution-and-reproducibility.md)、[result-brief-template.md](../research-experiment-loop/references/result-brief-template.md) 和 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)。

1. 逐项检查 manifest、日志、输出文件、行数、键、唯一索引、K/seed、模型/层位、commit/config/data/env identity、dirty patch，以及登记中的预注册分支。
2. 实际执行至少一次 R1 raw-artifact recompute，并达到项目配置的最低复现等级（`research_context.py` 输出的“最低复现等级”）；若要声称更高复现等级，再执行对应的 R2 sample replay 或 R3 independent rerun。达不到最低等级时如实报告实际等级，由用户决定是否例外，例外的原话和日期写入报告，并在计划条目的 `reproducibility_exception_ref` 中引用。把命令、输入 digest、容差、逐项差值和失败原因写入 report，不能只检查字段存在。
3. 对照协议审计“文字写了什么”和“代码实际做了什么”：目标方向、距离、参数是否生效、导出字段、样本配对、padding、随机种子和池内/全局口径都必须有证据；协议用了聚类 bootstrap 等区间统计时一并核对。
4. 先写 `observed`，再写 `inferred`，最后写 `planned`。结果可为 supported、bounded、refuted、inconclusive、invalid 或 superseded；`invalid` 不得当作负结果。
负结果或停止分支也在原 report 中记录：哪项预期落空、仍成立的观测、模型/数据范围、可复用产物与已知反例。技术无效的运行保留失效原因与恢复路径。已有后续复核或替代判决时链接它；未知的结论标为未定。

5. 写单次 run report/findings 与复现记录，更新登记的 tasks/result。然后记录计划完成：

   ```bash
   python3 scripts/ops/research_state.py complete <id> --findings <报告> --reproducibility <复现记录> --level <R0|R1|R2|R3>
   ```

   命令要求该计划的运行都已结束、两份文件存在、等级不低于项目最低等级（用户接受例外时加 `--exception <保存了用户决定的文件>`）。之后交给 `research-experiment-reconcile` 更新方向/ADR/claims/current，再用 [result-brief-template.md](../research-experiment-loop/references/result-brief-template.md) 向用户汇总。仅要求报告已有结果时采用只读模式，未实际重算就标 `not_recomputed`，不扩展成新实验。
6. 结果让人想改变方向时（转向、停止或重开一条路线），先按 [research-grill](../research-grill/SKILL.md#方向转变先过文献关) 查文献，再写方向结论；单凭这一次结果只能写这次运行观察到了什么。
