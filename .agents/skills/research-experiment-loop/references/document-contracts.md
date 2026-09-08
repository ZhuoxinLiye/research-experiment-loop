# 文档契约

每一种事实只有一个 canonical owner。其他文件只能链接、引用 claim/run/change ID 和不超过一段的摘要。日期使用 ISO 8601；未知值写 `unknown`，没有运行写 `not_started`；不要用空白值让读者猜。

## 研究状态四件套

### `docs/research/DIRECTION.md`

稳定方向和论文定位，不写某一次 runner 的详细进度。顶部 YAML：

```yaml
status: active | bounded | paused | closed
last_updated: YYYY-MM-DD
research_question: "..."
paper_position: "..."
```

正文固定包含：`confirmed_mechanisms`、`known_boundaries`、`open_questions`、`killed_or_deferred_routes`、`active_decision_refs`、`next_decision`。每条结论链接 CLAIM/ADR/findings，并写清模型、任务、预算和数据范围。

### `docs/research/CURRENT.md`

这是唯一的当前路由页。文件最顶部必须有 canonical YAML block：

```yaml
status: no_active_plan | planning | frozen | running | blocked | reviewing
last_updated: YYYY-MM-DD
active_change: none | change-id
active_changes: [] # 或 [change-id, ...]，必须与 ACTIVE_PLAN 中条目集合相同
current_plan: none # 有计划时为 docs/research/ACTIVE_PLAN.md#experiment-id
current_next_action: "一个可验证动作"
blocked_by: none | "..."
```

`active_change` 是当前主条目；并行任务写入 `active_changes`。紧随其后写一句话当前判决、关键事实短表、当前开放节点、唯一下一动作、事实源链接和最新 reconciliation。历史快照可保留，但必须有 `historical` 标记，不能把旧未完成计划混入 canonical block。

### `docs/research/ACTIVE_PLAN.md`

这是唯一的当前计划索引，可包含多个未结束实验条目；每个条目只索引一个 OpenSpec change，不把详细协议复制回来。顶部字段：

```yaml
status: no_active_plan # 有主条目时等于该条目的 status
last_updated: YYYY-MM-DD
active_experiment_count: 0
primary_experiment: none
experiments: []
```

所有条目统一放在 frontmatter 的 `experiments` 列表中；正文只写短摘要。无条目时使用上面的空索引。有一个条目时例如：

```yaml
status: design_only
last_updated: YYYY-MM-DD
active_experiment_count: 1
primary_experiment: stable-slug
experiments:
  - experiment_id: stable-slug
    status: design_only
    openspec_change_id: change-id
    openspec_validation: passed
    design_confirmed: false
    protocol_frozen: false
    protocol_sha256: none
    design_decision_ref: none
    execution_authorized: false
    execution_decision_ref: none
    plan_path: openspec/changes/change-id/
    findings_path: none
    reproducibility_path: none
```

条目必须链接包含决策问题、主张与反证条件、hypotheses、controls/baselines、统计、confounds、实现语义、novelty、cheapest kill、资源、产物、result branches、stop rules、user decisions/decision log 的 OpenSpec 合同。登记前用 `draft`/`grilling`、`openspec_change_id: none`、`plan_path: docs/<draft>.md` 保存未决设计；这些条目不进入 active_changes。登记后的草稿可用 `openspec_proposed`；既有设计迁移允许保留 `design_only`，结构校验不等于科学冻结。

冻结 hash 由 `scripts/ops/validate_research_loop.py` 的 `protocol_digest` 定义：依次哈希 proposal、design、按路径排序的 specs Markdown，每项是相对路径、NUL、文件字节、NUL。tasks/result 不参与 hash。设计确认和运行授权引用仓库中已保存的用户决定（允许 Markdown anchor）；不要从布尔值反推用户已同意。

完成后填写真实文件路径 `findings_path`、`reproducibility_path` 和 `reproducibility_level`（R0/R1/R2/R3），不能只在正文提到关键词。关闭条目后从活动索引移出，OpenSpec 和结果继续保留。

### `docs/research/PROGRESS.md`

当前运行索引不承载最终科学解释。frontmatter 示例：

```yaml
last_updated: YYYY-MM-DD
active_change: change-id
active_changes: [change-id]
active_run: none
status: not_started
runs: []
```

启动后 `runs` 每项含 `run_id`、`openspec_change_id`、`status`、`manifest_path`、`last_verified_progress`、`next_action`；`active_run` 指向当前主 change 的一个 run，`status` 与它相同。主计划仍在设计、其他计划正在运行时，主条目保留 `active_run: none` / `status: not_started`，其他并行 run 留在列表，不能被主 run 覆盖。详细身份只放在 manifest（JSON/YAML），至少有：

```yaml
run_id: "unique-run-id"
experiment_id: "stable-slug"
openspec_change_id: "change-id-or-none"
protocol_sha256: "frozen-protocol-sha256"
status: preflight | running | checkpointed | interrupted | blocked | completed | invalid
git_commit: "..."
branch: "..."
git_dirty: true | false | unknown
code_snapshot_path: "path-or-none"
code_snapshot_sha256: "sha256-or-none"
config_hash: "..."
data_revision: "..."
seed: 0 # 按冻结协议填写；多种随机过程须列出各自 seed
env_lock: "..."
server_id: "..."
gpu_info: "..."
pid: "..."
started_at: "YYYY-MM-DDTHH:MM:SSZ" # running 时必填，与 PID 一起核对进程身份
command: "..."
cwd: "..."
log_path: "..."
artifact_path: "..."
last_verified_progress: "..."
resume_command: "..."
integrity_checks: "..."
reproducibility_level: R0 | R1 | R2 | R3 | unknown
known_issues: "..."
next_action: "..."
```

所有 metadata 路径以仓库根目录为基准。命令中的 host 绝对路径照实记录；可交接的代码快照、manifest 和报告须有仓库相对路径或可验证的版本存储地址。校验器当前检查本地可访问路径，远程未下载证据不能伪装成已检查。并行运行不能共用 `run_id` 或产物目录。

### `docs/research/CLAIMS.md`

每行或每个短条目是一个可追踪 claim：

```yaml
claim_id: C-YYYYMMDD-01
claim_type: observation | mechanism | causal | method | scope
statement: "..."
status: open | supported | bounded | refuted | superseded
evidence: ["path/to/report", "path/to/artifact"]
scope: "model/task/budget/split"
forbidden_overclaim: "..."
related_adr: "ADR-NNNN | none"
last_verified: YYYY-MM-DD
```

## 其他 owner

- OpenSpec `proposal.md` 是为什么做和如何证伪；`specs/**/*.md` 是可验证行为 delta；`design.md` 是执行合同；`tasks.md` 是可验证工作；不能替代结果。
- `experiment_logs/<run>/manifest.*` 的机器/配置/数据/环境/协议身份冻结后不可覆盖；运行状态和进度字段随 checkpoint 更新，与 PROGRESS 一致。`report.md` 是该 run 的观察和限制。
- `docs/adr/*.md` 只记录需要长期记忆的高代价研究决策、冻结、否定和 claim scope；按已有 ADR 格式编号。
- `docs/handoffs/<slug>.md` 只记录跨对话/主机恢复所需的当前动作、进程和链接，复用 [handoff](../../handoff/SKILL.md)。
- `experiment_logs/experiment.md` 是 hook 维护的索引，不是当前状态或唯一结果来源。
- `docs/SUMMARY.md` 和实验导航是发布索引，不是科研事实源。
