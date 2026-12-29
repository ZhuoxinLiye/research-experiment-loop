# 文档契约

每一种事实只有一个 canonical owner。其他文件只能链接、引用 claim/run/change ID 和不超过一段的摘要。日期使用 ISO 8601；未知值写 `unknown`，没有运行写 `not_started`；不要用空白值让读者猜。

## 谁写哪些字段

同一个事实出现在几页顶部时，只有 owner 那一份由人或代理通过命令修改，其余由 `scripts/ops/research_state.py` 推导，不手写：

| 事实 | owner | 由脚本推导的副本 |
| --- | --- | --- |
| 计划的状态、登记、冻结、授权、结果路径 | ACTIVE_PLAN 的 `experiments` 条目（用 `research_state.py` 的命令修改） | ACTIVE_PLAN 的 `status`、`active_experiment_count`；CURRENT 的 `status`、`active_change`、`active_changes`、`current_plan`；PROGRESS 的 `active_change`、`active_changes` |
| 主计划是哪个 | ACTIVE_PLAN 的 `primary_experiment`（`research_state.py focus`） | 同上各页的主条目字段 |
| 运行的状态和进度 | 运行的 manifest（`research_run_support.py` 写） | PROGRESS 的 `runs` 条目、`active_run`、`status`；运行阻塞时 CURRENT 的 `blocked_by` |
| 下一动作 | CURRENT 的 `current_next_action`（`research_state.py next`，或各命令的 `--next`；主运行状态变化时取运行自己的下一动作） | 无 |
| 人为记录的阻塞 | CURRENT 的 `blocked_by`（`research_state.py block` / `unblock`） | CURRENT 的 `status: blocked` |
| 方向的文献依据 | DIRECTION 顶部的声明字段（`research_state.py direction`） | 无 |

每条命令写完会重新校验，新引入问题就把所有文件恢复原样。手改之后用 `research_state.py sync` 重新推导。事件与命令的对应见[状态机](state-machine.md#事件与命令)。

## 研究状态文档

### `docs/research/DIRECTION.md`

稳定方向和论文定位，不写某一次运行的进度。顶部 YAML 有 `status`、`last_updated`、`research_question`、`paper_position`，以及由 `research_state.py direction` 写入的文献依据声明字段（不手写，规则见 [research-grill](../../research-grill/SKILL.md#方向转变先过文献关)）。

正文固定包含：`confirmed_mechanisms`、`known_boundaries`、`open_questions`、`killed_or_deferred_routes`、`active_decision_refs`、`next_decision`。每条结论链接 CLAIM/ADR/findings。

### `docs/research/CURRENT.md`

唯一的当前路由页。顶部 YAML：

```yaml
status: no_active_plan | planning | frozen | running | blocked | reviewing
last_updated: YYYY-MM-DD
active_change: none | change-id
active_changes: [] # 或 [change-id, ...]，必须与 ACTIVE_PLAN 中条目集合相同
current_plan: none # 有计划时为 docs/research/ACTIVE_PLAN.md#experiment-id
current_next_action: "一个可验证动作"
blocked_by: none | "..."
```

除 `current_next_action` 和人为记录的 `blocked_by` 外都由脚本推导。正文写一句话当前判决、关键事实短表、开放节点、唯一下一动作和事实源链接。正文只写现在成立的内容：新情况替换旧文字，不在末尾追加带日期的记录；细节放运行报告、决定记录和 ADR，这里只放链接。

### `docs/research/ACTIVE_PLAN.md`

唯一的当前计划索引，可包含多个未结束条目；每个条目只索引一个登记，不复制协议。所有条目放在 frontmatter 的 `experiments` 列表，正文只写短摘要。一个条目例如：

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

条目链接的登记要包含：决策问题、主张与反证条件、假设、主对比与必要的对照、比较方法、混杂分诊、实现语义、先例、cheapest kill、资源、产物、结果分支、停止规则和用户决定。登记前用 `draft`/`grilling`、`openspec_change_id: none`、`plan_path: docs/<draft>.md` 保存未决设计。

冻结 hash 的算法以 `scripts/ops/validate_research_loop.py` 的 `protocol_digest` 为准（tasks 和结果不参与）。设计确认和运行授权引用仓库中已保存的用户决定，不从布尔值反推用户已同意。冻结、修改协议、完成、关闭、归档时写入的其余字段（文献关字段、`prior_protocol_sha256s`、`reproducibility_level`、`closure_note` 等）都由对应的 `research_state.py` 命令写入，见[状态机](state-machine.md#事件与命令)。实际复现等级低于项目配置的最低等级时，条目要有 `reproducibility_exception_ref` 指向用户的例外决定。

### `docs/research/PROGRESS.md`

当前运行索引，不承载科学解释。`runs` 条目由 `research_run_support.py` 写入，不手写；`active_run` 指向主 change 的一个 run。主计划还在设计、其他计划在运行时，主条目保留 `active_run: none`，并行 run 留在列表里。

运行的完整身份只放在 `experiment_logs/<run>/manifest.*`，由 `research_run_support.py init` 写入（代码、配置、数据、环境、协议、进程身份），机器/配置/数据/协议身份写入后不可覆盖。路径以仓库根目录为基准；并行运行不能共用 `run_id` 或产物目录；远程未下载的证据不能写成已检查。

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

### `docs/research/ARCHIVE.md` 与 `docs/research/history/`

已结束的条目由 `research_state.py archive` 从 ACTIVE_PLAN 和 PROGRESS 原样移到 ARCHIVE 的 `experiments:` / `runs:` 两个代码块，不删除；归档后 `research_context.py --experiment <id>` 仍能给出摘要。`research_state.py rotate <页面>` 把旧正文原样移到 `history/`，快照只供回查，`research_context.py --history <关键词>` 可搜索。

### `docs/research/PROFILE.md`

项目配置，由 [research-init](../../research-init/SKILL.md) 写入，其他技能和脚本只读。字段见 [docs/profile.md](../../../../docs/profile.md)。

## 页面长度

状态页每次会话都要被读一遍，越长，开头的当前事实越容易被旧记录淹没。校验命令和会话开头的“需要处理”会提示：

| 情况 | 提示条件 | 处理 |
| --- | --- | --- |
| 已结束的计划还留在活动索引 | 有这样的条目 | 主张和方向对齐之后 `research_state.py archive --finished` |
| 正文过长 | 正文超过预算：CURRENT、ACTIVE_PLAN、PROGRESS 各 12 kB，DIRECTION 24 kB | `research_state.py rotate <页面>`，然后只写现在成立的内容 |

这两项是提示，不让校验失败。

## 其他 owner

- OpenSpec `proposal.md` 是为什么做和如何证伪；`specs/**/*.md` 是可验证行为；`design.md` 是执行合同；`tasks.md` 是可验证工作；都不能替代结果。
- `experiment_logs/<run>/report.md` 是该 run 的观察和限制。
- `docs/adr/*.md` 只记录需要长期记忆的高代价研究决策，格式见 [ADR-FORMAT](../../domain-modeling/ADR-FORMAT.md)。
- `docs/handoffs/<experiment-id>.md` 只记录跨对话/主机恢复所需的动作、进程和链接，见 [handoff](../../handoff/SKILL.md)。
- 实验日志钩子维护的 `experiment_logs/experiment.md` 和 GitBook 导航只是索引，不是科研事实源。
