---
name: research-experiment-review
description: 复核科研实验的结果完整性、实现语义和可复现性，生成实验简报并明确其对研究方向的影响；不把单点显著性自动升级为方法主张。
---

# Research Experiment Review

这是 `research-experiment-loop` 的结果关口。读取 [execution-and-reproducibility.md](../research-experiment-loop/references/execution-and-reproducibility.md)、[result-brief-template.md](../research-experiment-loop/references/result-brief-template.md) 和 [document-contracts.md](../research-experiment-loop/references/document-contracts.md)。

1. 逐项检查 manifest、日志、输出文件、行数、键、唯一索引、K/seed、模型/层位、commit/config/data/env identity、dirty patch，以及 OpenSpec 预注册分支。
2. 实际执行至少一次 R1 raw-artifact recompute；若要声称更高复现等级，再执行对应的 R2 sample replay 或 R3 independent rerun。把命令、输入 digest、容差、逐项差值和失败原因写入 report，不能只检查字段存在。
3. 对照协议审计“文字写了什么”和“代码实际做了什么”：目标方向、距离、参数是否生效、导出字段、样本配对、padding、随机种子、聚类 bootstrap 和池内/全局口径都必须有证据。
4. 先写 `observed`，再写受范围约束的 `inferred`，最后写 `planned`。结果可为 supported、bounded、refuted、inconclusive、invalid 或 superseded；`invalid` 不得当作负结果。
5. 写单次 run report/findings 与复现记录，更新 OpenSpec tasks/result 和 PROGRESS 的审计索引；交给 `research-experiment-reconcile` 更新方向/ADR/claims/current 后，用 [result-brief-template.md](../research-experiment-loop/references/result-brief-template.md) 向用户汇总。仅要求报告已有结果时采用只读模式，未实际重算就标 `not_recomputed`，不扩展成新实验。
