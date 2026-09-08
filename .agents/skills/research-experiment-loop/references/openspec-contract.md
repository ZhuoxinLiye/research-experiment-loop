# OpenSpec 合同

OpenSpec 记录实验意图、执行合同和可验证任务；raw artifact、manifest、report 和当前状态仍各有自己的 owner。每个实验一个 change，change ID 不能复用给不同假设或不同数据口径。

## 首次初始化与创建顺序

在仓库根目录确认 `openspec` 可执行后，严格按这个顺序执行：

```bash
openspec init --tools claude,codex         # 只在仓库还没有 openspec/ 时执行；按客户端选择工具
openspec new change <stable-slug> --schema spec-driven
openspec instructions proposal --change <stable-slug>
openspec instructions specs --change <stable-slug>
openspec instructions design --change <stable-slug>
openspec instructions tasks --change <stable-slug>
```

`openspec instructions` 在没有 change 时会报 `No changes found`，指定 change 却不传 artifact 也会失败。首次初始化可以在 `design_only` 方案上执行，因为登记协议不等于运行授权。

## 必需 artifact

读取 change-specific instructions 后，至少创建：

- `proposal.md`：why、decision problem、what changes、non-goals、success/falsification；
- `specs/<capability>/spec.md`：至少一个 `## ADDED/MODIFIED/REMOVED/RENAMED Requirements` delta；每个 requirement 至少一个 `#### Scenario:`，用 WHEN/THEN 写可验证行为；
- `design.md`：hypotheses、比较臂和公平性、控制、统计单位/聚类/CI/多重比较、confounds、novelty、实现语义、成本、数据切分、seed、预期 artifacts、失败分支；
- `tasks.md`：每项使用 `- [ ] X.Y ...`，可以由命令、测试、完整性脚本或文档检查验证。

需要时增加 `observation.md`（预注册后的直接观察）、`result.md`（复核后的判决/限制/方向影响）和 `README.md`（入口链接）。不能只写 proposal/design/tasks 而跳过 spec delta；否则严格校验会失败。

## 验证命令

```bash
openspec status --change <id> --json
openspec validate <id> --type change --strict --no-interactive
```

`openspec validate --strict` 在没有指定 change 且非交互终端时可能只输出 `Nothing to validate`，不能作为成功证据。验证失败不能进入 `openspec_validated` 或 `frozen`。

冻结后改变假设、比较臂、指标、数据口径、seed、层位或停止规则，必须回到 plan/grill；若改变研究问题或导致旧结果不再可比，创建新 change 并把旧 change 标为 `superseded`。

在 `ACTIVE_PLAN.md`、`PROGRESS.md` 和 run manifest 中写入 change ID；在 change 的 README/result 中反向链接这三类事实源。OpenSpec archive 之后仍保留链接，不能删除历史。
