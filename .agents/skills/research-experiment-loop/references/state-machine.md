# 状态机与节点职责

## 计划状态

| 状态 | 含义 | 允许的下一步 | 禁止 |
| --- | --- | --- | --- |
| `draft` / `grilling` | 设计仍在追问，草稿已保存，可暂无 change ID | 继续 grilling 或登记 | 执行；把未答问题写成已确认 |
| `design_only` | 设计已写，用户暂不执行 | `awaiting_user` 或 `openspec_proposed` | GPU、结果 |
| `awaiting_user` | 等用户确认关键取舍或执行权 | 回到设计或登记 | 代替用户决定 |
| `openspec_proposed` | change 已创建，合同尚未验证 | `openspec_validated` 或回到设计 | 执行 |
| `openspec_validated` | 合同校验通过 | `frozen` 或 `design_only` | 执行 |
| `frozen` | 设计已确认，协议 hash 固定；运行授权独立记录 | 授权后 preflight | 未授权运行；无记录改协议 |
| `active` | 至少一个 run 已开始 | `completed`、blocked | 更换冻结语义 |
| `completed` | run 已结束，等待复核 | 复核后 `research_state.py complete` | 未复核就下方向结论 |
| `superseded` / `abandoned` | 被替代或放弃，记录原因 | 新问题建新 change | 重新当作 active；复用旧 run 身份 |
| `no_active_plan` | 当前没有未结束计划 | 新计划 | 假装存在执行任务 |

## 运行状态

运行状态属于 `PROGRESS.md` 的 run 条目，不能用计划状态代替：

| 运行状态 | 含义 | 允许的下一步 |
| --- | --- | --- |
| `not_started` | 已登记但没有启动 | preflight |
| `preflight` | 廉价 kill、资源和语义检查中 | running 或 blocked |
| `running` | 正在执行 | checkpointed/completed/interrupted/blocked |
| `checkpointed` | 已留下可恢复进度 | resume/running/blocked |
| `interrupted` | 进程退出，原因可核查 | resume/blocked/invalid |
| `blocked` | 外部资源或内部错误阻止推进 | 修复后回到 preflight，或放弃 |
| `completed` | 输出完整，尚未科学复核 | 复核 |
| `invalid` | 完整性、身份或语义失败 | 修复后新 run |

## 计划与运行的映射

| 计划状态 | 允许的 run 状态 |
| --- | --- |
| `draft` 到 `openspec_validated` 的设计状态 | `not_started` |
| `frozen` | `not_started`；已授权后可为 `preflight`、`blocked` |
| `active` | 任意运行状态 |
| `completed` | `completed`、`invalid` |
| `superseded`、`abandoned` | 不得新建 run |

## 事件与命令

状态不手写。下表每个事件对应一条命令；命令写入所属的记录，推导其余各页的字段，重新校验，校验不过就把所有文件恢复原样并说明原因。项目原有的问题不妨碍新的改动，只有这次改动新引入的问题才会被撤回。

| 事件 | 命令 | 命令核对什么 |
| --- | --- | --- |
| 草稿纳入索引 | `research_state.py add <id> --draft <草稿文件>` | 草稿文件存在 |
| 登记纳入索引 | `research_state.py add <id> [--change <登记 ID>] [--status <状态>]` | 登记校验通过（`openspec_proposed`、`awaiting_user` 除外） |
| 设计阶段之间移动 | `research_state.py stage <id> <状态> [--change <登记 ID>]` | 已冻结的计划不能退回设计状态 |
| 用户确认设计，冻结 | `research_state.py freeze <id> --decision <记录> <文献关参数>` | 决定记录存在；登记校验通过；文献关三选一 |
| 用户授权执行 | `research_state.py authorize <id> --decision <记录>` | 已冻结；协议与冻结时的哈希一致 |
| 用户批准修改协议 | `research_state.py amend <id> --decision <记录>` | 协议确有变化；旧哈希保留 |
| 建立运行身份 | `research_run_support.py init --run <目录> --change <登记 ID> --config <配置> --source <源码> -- <命令>` | 计划已冻结并授权；工作树身份可记录 |
| 启动、续跑 | `research_run_support.py exec --run <目录> [--resume]` | 源码、配置、协议、授权没有变；运行没有结束、没有在跑 |
| 记录进度或故障 | `research_run_support.py checkpoint --run <目录> --status <状态> --progress "…" --next "…"` | 运行身份不被改写 |
| 复核完成 | `research_state.py complete <id> --findings <报告> --reproducibility <记录> --level <R级>` | 运行都已结束；两份文件存在；不低于最低复现等级 |
| 被替代或放弃 | `research_state.py close <id> --as superseded\|abandoned --note "…"` | 没有仍在进行的运行 |
| 移出活动索引 | `research_state.py archive <id>…` 或 `archive --finished` | 只归档已完成、被替代或放弃的计划 |
| 换主计划、改下一动作、记阻塞 | `research_state.py focus <id>`、`next "…"`、`block "…"`、`unblock` | 计划在索引中 |
| 改动方向页之后 | `research_state.py direction <文献关参数>` | 综述通过检查，或跳过记录存在，或确实没有改变方向 |
| 页面正文过长 | `research_state.py rotate <CURRENT\|ACTIVE_PLAN\|PROGRESS\|DIRECTION>` | 页面有正文 |
| 手改之后修复 | `research_state.py sync`（`--check` 只报告） | 无 |

两处状态会自动变化，不需要命令：已冻结并授权的计划在它的运行开始后成为 `active`；主运行 `blocked` 时首页成为 `blocked`，运行继续后恢复。运行状态变化时，运行自己的下一动作成为首页的下一动作。

设计确认、协议冻结、运行授权分别记录。用户说“开始设计但不要做”时可以登记、确认、冻结设计，但不能启动 run。关键假设改变时旧 change 标 `superseded` 并新建 change，不在旧结果上覆盖。研究方向的讨论不受限制；改方向页或冻结改方向的设计时，`direction` 和 `freeze` 核对文献依据（见 [research-grill](../../research-grill/SKILL.md#方向转变先过文献关)）。

## 并行实验

`ACTIVE_PLAN.md` 可以有多个未结束条目，各有独立 `experiment_id`、change、状态和用户决策；`CURRENT.md` 的 `current_plan` 指主条目。每个并行条目有独立的 run ID、输出目录、manifest 和日志，不能用一个模糊的“当前实验”代表多个 runner。

## 结果分支

- `supported`：预注册主判决通过。
- `bounded`：只在明确的模型/任务/预算范围成立。
- `refuted`：反证条件满足，保留负结果并考虑 ADR。
- `inconclusive`：效应太小或数据质量不足，不等于支持或否定。
- `invalid`：输出错配、语义错误、身份不一致或完整性失败；修复重跑，不能作为负结果。
- `superseded`：旧结果仍是真实观察，但已被更好的结果替代。
