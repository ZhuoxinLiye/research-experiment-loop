---
name: research-experiment-loop
description: 规划、冻结、执行、复核和总结本仓库科研实验的完整循环；规划先做基于文档和证据的 research-grill，通过 OpenSpec 注册每个实验，并维护唯一的当前状态、进展、结果和方向文档。不用于普通代码修改或一次性分析。
---

# Research Experiment Loop

这是本仓库科研实验的流程路由器。新实验在测量前必须通过 OpenSpec 登记。历史实验保留原协议和证据身份，按需补登记并标为 retrospective，不能伪装成运行前预注册，也不能因缺少新格式而抹去旧结果。

## 先判断请求模式

根据用户意图进入一个模式，并保留状态词的含义：

- `plan`：只审计上下文、追问和写设计；用户没有明确同意执行时，到 `awaiting_user` 停止。
- `register`：把稳定设计写入 OpenSpec，验证 change；登记不等于执行授权。
- `run`：只对明确批准且处于 `frozen` 的实验执行 preflight 和 runner。
- `checkpoint` / `resume`：复用 [handoff](../handoff/SKILL.md)，记录长任务进度并从最近一个可验证动作恢复，不重复启动已有完成产物。
- `review`：检查产物完整性、代码实际语义、统计和复现性，写 result/findings/实验简报；不因为显著性自动改变方向。
- `reconcile`：解决当前状态、计划、ADR、结果和 GitBook 导航之间的冲突，标记 superseded/blocked，而不是静默覆盖历史。

如果用户只要求方向综述、代码审查或报告已有结果，不创建实验；将请求路由到最小必要模式。`design_only` 永远不是执行授权。

## 标准循环

按以下顺序推进，每一关结束就更新该关的唯一 owner 文档：

1. **Context audit**：先读 `docs/research/CURRENT.md`、`DIRECTION.md`、`ACTIVE_PLAN.md`、`PROGRESS.md`、相关 `CLAIMS.md`、`docs/adr/`、冻结协议、findings/report、`experiment_logs/experiment.md` 和实际代码/配置。检查 `git status`、当前 commit、OpenSpec 状态和是否有运行中的进程。
2. **Research grill**：规划的第一项实际工作必须读取并执行 `.claude/skills/grill-with-docs/SKILL.md`、`.claude/skills/grilling/SKILL.md` 和 `.claude/skills/domain-modeling/SKILL.md` 的设计树要求，再使用 `.agents/skills/research-grill` 沉淀证据。`grill-with-docs` 标记为 `disable-model-invocation: true`，因此 Codex 要明确执行其语义，不能声称它被自动调用。事实由 agent 从仓库和文献核对；需要用户决定的取舍逐轮询问。必须覆盖主张与证伪、对照、统计单位、混杂、先例/新颖性、成本和 cheapest kill。
3. **Design**：草稿及未答问题写入稳定协议页，ACTIVE_PLAN 用 `draft`/`grilling` 条目索引；稳定后移交 OpenSpec 作为合同唯一 owner。历史来源保留并链接。用户说“不要做”时维持 `execution_authorized: false`；仍可完成登记。
4. **OpenSpec register**：设计稳定后就登记，不把登记和执行授权混为一件事。首次使用时运行 `openspec init --tools codex`；再运行 `openspec new change <stable-slug> --schema spec-driven`；change 创建后分别运行 `openspec instructions proposal --change <id>`、`specs`、`design` 和 `tasks`。按 instructions 创建 `proposal.md`、至少一个 `specs/<capability>/spec.md` delta、`design.md` 和 `tasks.md`，必要时写 observation/result；运行 `openspec status --change <id> --json` 和 `openspec validate <id> --type change --strict --no-interactive`。change ID 必须双向写入 ACTIVE_PLAN 和 PROGRESS。详见 [openspec-contract.md](references/openspec-contract.md)。
5. **Freeze**：无未决设计问题、用户已确认设计、OpenSpec 验证通过且预期产物/停止规则齐全后，记录 `design_confirmed`、`protocol_frozen`、决定出处和 `protocol_sha256`，将计划设为 `frozen`。`execution_authorized` 独立记录并沿用已有授权；没有运行授权也可冻结设计，只有启动测量时必须已授权。实现按合同开发，并在测量前检查代码语义。
6. **Preflight / run**：先做廉价 kill、语法/contract/synthetic smoke、数据键和 padding 检查、资源检查。资源不足、外部 GPU 进程、OOM、runner 中断或 partial output 时进入 `blocked`/`interrupted`/`checkpointed`，保留恢复命令；不得抢占或杀无关进程，不得重复启动已完成 runner。
7. **Review**：先逐文件核验行数、键、唯一索引、K、seed、模型/层位、代码和配置 hash、日志、产物与预注册分支，再按复现等级重算指标或抽样重放。检查实现语义是否真的等于设计语义（距离、目标方向、参数生效、export whitelist、数据配对、bootstrap seed、池内/全局口径）。结果必须分为 `observed`、`inferred`、`planned`。
8. **Brief / reconcile**：review 写结果与复现证据；reconcile 负责一次性更新 CLAIMS、ADR、DIRECTION、CURRENT 和计划/运行索引。只在结果影响对应事实时改该 owner。运行 `python scripts/ops/validate_research_loop.py`，再给用户简报和下一轮最小决策。下一轮规划可继续，启动下一实验仍受用户范围/资源预算约束。

## 不可绕过的边界

- 实验执行是显式授权动作。`plan`、`design_only`、`awaiting_user`、OpenSpec `proposed`、`openspec_validated` 都不能启动 GPU 或生成结果；OpenSpec 登记本身不等于执行授权。
- “已有结果”不是“当前结论”。当前唯一判决只能在 `CURRENT.md`；旧计划必须链接并标记 `superseded`，不能留在当前文档的未完成清单中。
- ADR 记录高代价或不可逆的研究决定，不复制完整协议；OpenSpec 记录意图和执行合同；raw artifacts、manifest 和 report 记录事实；当前文档只做导航和短判决。
- 未知运行字段写 `unknown`，不要猜。若 Git 文件未被追踪或 GitBook 导航未通过，不能声称交接完成。
- 修改 `experiment_logs/` 下结果产物后，结束前必须运行仓库 hook：

  ```bash
  python scripts/hooks/experiment_log_hook.py --from-hook --agent <client>

  仅在目标仓库提供该 hook 时执行；没有 hook 时，在 run report 中记录结果索引即可。
  ```

- 写入 `docs/` 后检查 `python scripts/gitbook/generate_navigation.py --check`；需要更新导航时先运行不带 `--check` 的命令，再重新检查。

## 唯一事实源

阶段入口依次是 [plan](../research-experiment-plan/SKILL.md)、[register](../research-experiment-register/SKILL.md)、[run](../research-experiment-run/SKILL.md)、[review](../research-experiment-review/SKILL.md)、[reconcile](../research-experiment-reconcile/SKILL.md)；handoff 是跨阶段操作。每次关口更新对应 owner，并记录状态变更理由与下一动作；不要为同一事实复制多份文档。

| 事实 | owner | 其他文档如何引用 |
| --- | --- | --- |
| 稳定研究问题、论文定位、开放/排除路线 | `docs/research/DIRECTION.md` | 链接和一行摘要 |
| 当前判决、唯一下一动作、当前阻塞 | `docs/research/CURRENT.md` | 不在别处重写 |
| 当前 active/frozen 设计索引（可含多个并行条目） | `docs/research/ACTIVE_PLAN.md` | 每条详细协议链接一个 OpenSpec change |
| 运行中的命令、进度、恢复动作和运行索引 | `docs/research/PROGRESS.md` | 每个 run 链接 manifest |
| 单次 run 的机器、配置、数据和环境身份 | `experiment_logs/<run>/manifest.*` | PROGRESS 只链接 |
| 单次 run 的观察、判决、限制 | `experiment_logs/<run>/report.md` 或 findings | CURRENT/CLAIMS 只引用 |
| 研究 claim 及范围/禁用过度主张 | `docs/research/CLAIMS.md` | DIRECTION 只引用 claim ID |
| 不可逆或高代价研究决策 | `docs/adr/*.md` | OpenSpec/findings 引用 ADR |
| 跨对话/主机交接 | `docs/handoffs/<slug>.md` | 引用上述 owner，不复制结论 |

格式和状态机见：

- [state-machine.md](references/state-machine.md)
- [document-contracts.md](references/document-contracts.md)
- [openspec-contract.md](references/openspec-contract.md)
- [execution-and-reproducibility.md](references/execution-and-reproducibility.md)
- [result-brief-template.md](references/result-brief-template.md)
- [scenario-matrix.md](references/scenario-matrix.md)
