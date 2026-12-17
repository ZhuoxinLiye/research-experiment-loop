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

稳定方向和论文定位，不写某一次 runner 的详细进度。顶部 YAML：

```yaml
status: active | bounded | paused | closed
last_updated: YYYY-MM-DD
research_question: "..."
paper_position: "..."
literature_ref: none            # 当前方向所依据的文献综述
literature_skip_ref: none       # 或：用户决定不查文献的记录
direction_declared_on: YYYY-MM-DD
question_sha256: "..."          # 声明时的研究问题与论文定位
direction_sha256: "..."         # 声明时的整页内容（不计空白和 last_updated）
```

正文固定包含：`confirmed_mechanisms`、`known_boundaries`、`open_questions`、`killed_or_deferred_routes`、`active_decision_refs`、`next_decision`。每条结论链接 CLAIM/ADR/findings，并写清模型、任务、预算和数据范围。

后五个字段是这一页的“文献依据声明”，由 `research_state.py direction` 写，不手写。本页写着研究问题、论文定位和哪些路线成立、有界或被放弃，这些正是最容易只凭本项目结果下的结论，所以每次改动本页都要声明一次，三选一：

- `--literature <综述>`：方向转变，已调研；综述要通过 `scripts/literature/check_synthesis.py`。
- `--literature-skipped <文件#锚点>`：方向转变，用户决定跳过；文件里有用户原话和日期。
- `--same-direction`：没有改变方向。要求此前已有综述或跳过决定，并且研究问题和论文定位没有变。

本页内容与声明时不一致时校验不通过，直到重新声明。只调整换行和空白不算改动。初始化时建立的方向页带有一条“尚无文献依据”的声明；接管旧项目时原有的方向页没有声明，第一次声明之后开始受检查。项目配置关闭文献关时，`direction` 不带参数即可。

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

`active_change` 是当前主条目；并行任务写入 `active_changes`。除 `current_next_action` 和人为记录的 `blocked_by` 外，这些字段都由脚本推导（见[谁写哪些字段](#谁写哪些字段)）。

紧随其后的正文写一句话当前判决、关键事实短表、当前开放节点、唯一下一动作、事实源链接和最新一次 reconciliation。正文写现在成立的内容：新情况替换旧文字，不在末尾追加带日期的记录；过程和细节的出处是运行报告、决定记录、ADR 和归档，这里只放链接。需要保留旧正文时用 `research_state.py rotate CURRENT`，它把旧正文原样移入 `docs/research/history/`；不要把旧未完成计划混入 canonical block。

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

冻结时条目还记录它与文献关的关系（`research_state.py freeze` 写入，字段含义见 [research-grill](../../research-grill/SKILL.md#方向转变先过文献关)）：

```yaml
direction_change: true | false
literature_ref: docs/literature/syntheses/<综述>.md   # 方向转变，已调研
literature_skip_ref: <文件#锚点>                       # 方向转变，用户决定跳过
continues_direction_of: <此前的计划 ID | DIRECTION>    # 没有改变方向
```

`direction_change: true` 的条目必须有综述或跳过记录之一；`false` 的条目必须写明沿用谁。用户批准修改已冻结的协议时（`research_state.py amend`），被替换的哈希追加到 `prior_protocol_sha256s`，批准记录追加到 `amendment_decision_refs`，此前在旧哈希下的运行仍然有效。

完成后填写真实文件路径 `findings_path`、`reproducibility_path` 和 `reproducibility_level`（R0/R1/R2/R3），不能只在正文提到关键词（`research_state.py complete`）。实际等级低于项目配置的 `minimum_reproducibility` 时，条目还要有 `reproducibility_exception_ref`，指向保存了用户例外决定的文件，否则校验不通过。被替代或放弃的条目记 `closed_on` 和 `closure_note`（`research_state.py close`）。关闭条目后用 `research_state.py archive` 从活动索引移出，OpenSpec 和结果继续保留。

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

`runs` 条目由 `research_run_support.py` 在建立运行身份和每次检查点时写入，不手写。每项含 `run_id`、`openspec_change_id`、`status`、`manifest_path`、`last_verified_progress`、`next_action`；`active_run` 指向当前主 change 的一个 run，`status` 与它相同。主计划仍在设计、其他计划正在运行时，主条目保留 `active_run: none` / `status: not_started`，其他并行 run 留在列表，不能被主 run 覆盖。详细身份只放在 manifest（JSON/YAML），至少有：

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
start_ticks: "..."                 # 有 /proc 的系统上记录，用来识别 PID 被别的进程重用
exit_code: 0                       # 由 exec 在进程结束时记录
ended_at: "YYYY-MM-DDTHH:MM:SSZ"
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

### `docs/research/ARCHIVE.md`

已完成、被替代或放弃的条目从 ACTIVE_PLAN 和 PROGRESS 原样移到这里，不删除。页面中有且只有两个分别以 `experiments:` 和 `runs:` 开头的 YAML 代码块，条目格式与原索引相同，其余文字是说明：

```yaml
experiments: []
```

```yaml
runs: []
```

活动索引和归档之间 `experiment_id`、`run_id` 不得重复。仍需留在运行索引页、但不属于当前计划的运行，放在 PROGRESS 的 `historical_runs` 列表。移动由 `research_state.py archive` 完成：条目追加到两个代码块末尾，页面原有内容不改动；归档后 `research_context.py --experiment <id>` 仍能给出该计划的摘要。

### `docs/research/history/`

`research_state.py rotate <页面>` 把某一页的正文原样移到这里，文件名是 `<页面>-<日期>.md`，页面本身只留标题和指向快照的链接，等待重写。快照只供回查，不再更新，也不是任何事实的 owner；`research_context.py --history <关键词>` 会搜索它们。

## 页面长度

状态页每次会话都要被读一遍，越长，开头的当前事实越容易被后面的旧记录淹没。两种办法让它们保持短，校验命令和会话开头的“需要处理”都会提示：

| 情况 | 提示条件 | 处理 |
| --- | --- | --- |
| 已完成、被替代或放弃的计划还留在活动索引 | 有这样的条目 | 主张和方向对齐之后 `research_state.py archive --finished` |
| 正文过长 | 正文（不含顶部 YAML）超过预算：CURRENT、ACTIVE_PLAN、PROGRESS 各 12 kB，DIRECTION 24 kB | `research_state.py rotate <页面>`，然后只写现在成立的内容 |

这两项是提示，不让校验失败：计划可以在活动索引里等主张对齐，预算也只是提醒。

### `docs/research/PROFILE.md`

项目配置：本项目怎样使用这套技能。由 [research-init](../../research-init/SKILL.md) 通过 `scripts/ops/research_init.py` 写入，其他技能和脚本只读。顶部 YAML：

```yaml
suite: research-experiment-loop
suite_version: "x.y.z"
initialized: YYYY-MM-DD
last_updated: YYYY-MM-DD
mode: new | adopt                  # 新项目，或接管已有结果的项目
registration: plain | openspec     # 登记方式；两种方式目录结构相同
navigation: none | gitbook         # 是否生成并校验 GitBook 导航
language: zh | en
minimum_reproducibility: R0 | R1 | R2 | R3
experiment_log_hook: true | false
commit_guard: true | false
literature_gate: true | false      # 方向转变是否必须先查文献
python: python3                    # 运行套件脚本的解释器
compute: "..."                     # 计算环境和共用约束
execution_authorization: "..."     # 谁能授权执行，授权覆盖什么
default_budget: "..."
independent_review: "..."          # 什么算独立复核
```

正文的“决定记录”逐行保存每项设置的取值和来源：用户原话与日期，或“默认值，未经用户确认”。校验命令和钩子命令由这些字段推出，以 `scripts/ops/research_context.py` 的输出为准。没有本页的旧仓库按原有做法处理：OpenSpec 登记，文献关开启；导航和实验日志钩子按仓库里是否已有它们维护的文件判断（带生成标记的 `docs/SUMMARY.md`、带钩子标记的 `experiment_logs/experiment.md`），不看脚本是否存在。

## 其他 owner

- OpenSpec `proposal.md` 是为什么做和如何证伪；`specs/**/*.md` 是可验证行为 delta；`design.md` 是执行合同；`tasks.md` 是可验证工作；不能替代结果。
- `experiment_logs/<run>/manifest.*` 的机器/配置/数据/环境/协议身份冻结后不可覆盖；运行状态和进度字段随 checkpoint 更新，与 PROGRESS 一致。`report.md` 是该 run 的观察和限制。
- `docs/adr/*.md` 只记录需要长期记忆的高代价研究决策、冻结、否定和 claim scope；按已有 ADR 格式编号。
- `docs/handoffs/<slug>.md` 只记录跨对话/主机恢复所需的当前动作、进程和链接，复用 [handoff](../../handoff/SKILL.md)。
- 启用实验日志钩子时，`experiment_logs/experiment.md` 是 hook 维护的索引，不是当前状态或唯一结果来源。
- 启用 GitBook 导航时，`docs/SUMMARY.md` 和实验导航是发布索引，不是科研事实源。
