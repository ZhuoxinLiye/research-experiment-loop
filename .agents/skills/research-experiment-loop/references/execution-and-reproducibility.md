# 执行与可复现性

## 启动前 preflight

按成本从低到高检查：编译、单元与 contract tests、合成数据冒烟、数据 split/键/顺序、填充与特殊 token、参数实际生效、输出目录可写、资源、commit 和环境锁定。先跑能杀死假设的最小切片，再申请完整资源。

## 运行身份与脏工作树

运行身份（命令、主机、GPU、PID、commit、dirty 状态、config/data/env/协议 hash、seed、日志和产物路径）由 `scripts/ops/research_run_support.py init` 写入 manifest，不手填。

工作树不干净时，保存相对 HEAD 的 diff（`git diff HEAD --binary`，含 staged）和该 run 依赖的未跟踪源码，或可恢复的源码快照；不收集模型、数据或凭据。无法恢复源码时身份审计不通过，不声称可复现。代码或配置 hash 与冻结合同不一致时，分离 run 身份，保留旧 manifest。

## 启动与结束

登记的命令通过 `research_run_support.py exec --run <运行目录>` 启动。它在启动前核对源码、配置、协议和授权没有变；运行开始前记下 PID 和 `running`；进程结束时记下退出码和结束状态（脚本自己写了 `invalid` 等状态就保留），然后重新校验文档并执行项目启用的实验日志钩子。

这些由进程自己完成，不依赖代理是否在场。需要脱离终端时把整条 `exec` 交给 nohup、tmux 或调度器。机器重启或进程被强杀时，下一次 `research_context.py` 会在“需要处理”里列出“记录为 running 但进程已不在本机”的运行。续跑用 `exec --resume`。

退出码 0 只说明进程正常结束，不说明结果有效。

## 复现等级

- `R0` identity：输入、输出、commit/config/data/env 身份和完整性字段齐全；不代表重算过。
- `R1` recompute：从保存的 raw artifact 独立重算主要指标，计数/键/集合应精确一致，浮点指标按协议中预先写明的容差比较。
- `R2` replay-smoke：在同一合同、固定 seed 和保存的代码快照上抽样重放，记录逐项差异。
- `R3` independent rerun：独立进程/主机按冻结合同重跑，报告输入 digest 和输出差异；只有这一等级支持强的端到端复现表述。

键/行数/索引要求精确一致；浮点容差在运行前写进合同，没有容差时只报告实际差值，不能看到结果后补阈值。不可重算的指标标 `not_recomputed`。即使结果是 failed 或 partial，也要留下复现报告。

## 中断与资源

- GPU 被外部任务占用：记录观察和等待动作，不抢占、不杀无关进程。
- OOM 或异常退出：保留 stderr、partial output 和恢复命令，先做完整性检查。partial output 不进最终统计；恢复必须用同一冻结 config，变了就新 run。
- 已完成输出：先验证行数、键和 metadata，不重复启动。
- 长任务切换代理或主机：用 [handoff](../../handoff/SKILL.md)。

## 结果完整性与语义审计

至少检查：预期行数；样本键是否正确配对；预算、候选集大小和无重复索引；含填充或缺失输入的样本；协议写明的模型、层位、prompt、seed 等设置；度量的定义和方向；参数是否真正传到被测部件；子集指标与全局指标是否混用；代码/配置/data/env 身份是否匹配。

协议文字、实际代码和产物 metadata 三者不一致时，先判 `invalid` 或 `bounded`，不要用结果反推实现本来应该是什么。

启用实验日志钩子时，手动写入 `experiment_logs/` 结果文件后按 AGENTS.md 的“实验日志”一节运行钩子；`exec` 启动的运行会自动执行。自动索引不是结果审计。
