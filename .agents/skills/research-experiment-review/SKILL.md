---
name: research-experiment-review
description: 复核运行产物与复现证据，记录结果及其适用范围。
---

# Research Experiment Review

这是 `research-experiment-loop` 的结果关口。读取 [execution-and-reproducibility.md](../research-experiment-loop/references/execution-and-reproducibility.md) 和 [result-brief-template.md](../research-experiment-loop/references/result-brief-template.md)。

1. 按执行文档的“结果完整性与语义审计”逐项检查 manifest、日志、输出和登记中的预注册分支，并对照协议核对“文字写了什么”和“代码实际做了什么”，每项都要有证据。
2. 实际执行至少一次 R1 重算，并达到项目的最低复现等级（`research_context.py` 输出）；要声称更高等级再做 R2/R3。达不到时如实报告实际等级，由用户决定是否例外，原话和日期写入报告。把命令、输入 digest、容差、逐项差值写入报告，不能只检查字段存在。
3. 先写 `observed`，再写 `inferred`，最后写 `planned`。结果为 supported、bounded、refuted、inconclusive、invalid 或 superseded；`invalid` 不得当作负结果。负结果记哪项预期落空、仍成立的观察和可复用产物；技术无效的运行记失效原因与恢复路径。
4. 写运行报告和复现记录，更新登记的 tasks/result，然后：

   ```bash
   python3 scripts/ops/research_state.py complete <id> --findings <报告> --reproducibility <复现记录> --level <R0|R1|R2|R3>
   ```

   用户接受例外时加 `--exception <保存了用户决定的文件>`。之后交给 `research-experiment-reconcile`，再用结果简报模板向用户汇总。只要求报告已有结果时采用只读模式，未重算就标 `not_recomputed`。
5. 结果让人想转向、停止或重开路线时，报告只写这次观察到了什么；方向结论落档前按 [research-grill](../research-grill/SKILL.md#方向转变先过文献关) 查文献。
