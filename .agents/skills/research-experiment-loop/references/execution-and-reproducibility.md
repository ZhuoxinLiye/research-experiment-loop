# 执行与可复现性

## 启动前 preflight

按最小成本顺序检查：shell/Python 编译、单元与 contract tests、synthetic runtime smoke、数据 split/键/顺序、填充与特殊 token、候选集和索引唯一性、参数实际生效、输出目录可写、GPU/CPU/磁盘/显存、commit 和环境锁定。先做能杀死假设的最小切片，再申请完整资源。

## 运行身份与脏工作树

每个 run 必须记录：`run_id`、`experiment_id`、`openspec_change_id`、完整命令、cwd、host/server、GPU 信息、PID、branch、git commit、dirty 状态、代码版本、config hash、data revision、seed、env lock、日志路径和 artifact 路径。字段未知写 `unknown`；没有 run 写 `not_started`。这些字段由 `scripts/ops/research_run_support.py init` 生成。

## 启动与结束

登记的命令通过 `scripts/ops/research_run_support.py exec --run <运行目录>` 启动：

1. 启动前核对源码、配置和协议与建立身份时一致，计划仍然已冻结并授权；已结束或正在运行的 run 拒绝再次启动。
2. 命令开始之前，manifest 已记下 PID、启动时间和 `running` 状态，输出写入日志。
3. 进程结束时记录 `exit_code` 和 `ended_at`。运行脚本没有自己写结束状态时，退出码 0 记为 `completed`，非 0 记为 `interrupted`；脚本自己写了（例如完整性检查失败记 `invalid`）就保留脚本的判断。
4. 随后重新校验文档，把结果写在日志末尾；项目启用了实验日志钩子时一并执行。

这四步由进程自己完成，不依赖哪个代理还在场、哪个客户端有什么功能。需要脱离终端时把整条 `exec` 命令交给 nohup、tmux 或调度器。机器重启或进程被强杀时第 3 步来不及执行，下一次 `research_context.py` 会在“需要处理”里列出“记录为 running 但进程已不在本机”的运行；在别的主机上记录的运行，本机只提示无法核对。续跑用 `exec --resume`，执行 manifest 里的 `resume_command`。

“退出码 0”只说明进程正常结束，不说明结果有效；有效性由运行脚本自己的完整性检查和之后的复核判断。

若 `git status --short` 非空，保存相对 HEAD 的相关 staged/unstaged diff（`git diff HEAD --binary`）以及实际依赖的未跟踪源码，或保存可恢复源码快照。单独 `git diff` 不含 staged/未跟踪文件，不能恢复未提交的实现。仅包含该 run 依赖的源文件和配置，不收集模型、数据或凭据；manifest 记录基准 commit、文件清单、`code_snapshot_path`、`code_snapshot_sha256`。无法恢复源码时保持身份审计未通过，不声称可复现。配置或代码 hash 与冻结合同不一致时，分离 run 身份并审计偏差，保留旧 manifest。

## 复现等级

- `R0` identity：输入、输出、commit/config/data/env 身份和完整性字段齐全；不代表重算过。
- `R1` recompute：从保存的 raw artifact 独立重算主要指标，计数/键/集合应精确一致，浮点指标按协议中预先写明的绝对/相对容差比较。
- `R2` replay-smoke：在同一合同、固定 seed 和保存的代码快照上抽样重放，记录样本、命令、日志和逐项差异。
- `R3` independent rerun：独立进程/主机按冻结合同重跑确认集，并报告输入 digest 和输出差异（协议用了区间统计时一并报告区间）；只有这一等级支持强的端到端复现表述。

合同必须在运行前写出容差。键/行数/选择索引要求精确一致；浮点容差按指标和数值实现预先决定。没有数值容差时只报告实际差值，不能看到结果后补阈值再判通过。不可重算的指标标 `not_recomputed`。归档时必须有复现报告，即使结果是 failed、partial 或 not_recomputed，也要留下实际证据和限制。

## 中断与资源分支

- GPU 被外部任务占用：记录观察到的进程/设备和等待动作，不抢占、不杀无关进程。
- OOM、驱动错误或 runner 异常退出：保留 stderr、partial output 和恢复命令，先做完整性检查；判断是否能从 checkpoint 续跑。
- 已完成输出：先验证行数、键、唯一性和 metadata，再决定是否需要补缺，不重复启动。
- partial output：标 `checkpointed`/`interrupted`，不得参与最终统计；恢复必须使用同一冻结 config，变更则新 run。
- 长任务切换 agent/主机：调用 [handoff](../../handoff/SKILL.md)，记录 PID、命令、日志、产物、最近进度和最小 resume action。

## 结果完整性与语义审计

至少检查：预期行数；样本键是否正确配对；预算、候选集大小和无重复索引；含填充或缺失输入的样本；模型、层位、prompt、seed 等协议写明的设置；导出字段；度量的定义和目标方向；参数是否真正传到被测部件；子集内指标与全局指标是否混用；bootstrap 是否依赖稳定 seed 而非 Python hash；代码/配置/data/env identity 是否匹配。

“脚本成功退出”只证明进程结束，不证明实验有效。协议文字、实际代码和产物 metadata 三者不一致时，先判 `invalid` 或 `bounded`，不要用结果反推实现本来应该是什么。

## Hook

项目启用了实验日志钩子时（见项目配置），任何新建或修改 `experiment_logs/` 结果文件后运行：

```bash
python3 scripts/hooks/experiment_log_hook.py --from-hook --agent <agent>
```

解释器以项目配置为准。用 `exec` 启动的运行结束时会自动执行这条命令；手动写入结果文件后仍需自己运行。Codex 保留 `CODEX_THREAD_ID`；hook 无法写索引时检查 `experiment_logs/unloaded/` 的 pending payload。没有启用钩子时，在 run report 中记录结果位置即可。自动索引不是结果审计。
