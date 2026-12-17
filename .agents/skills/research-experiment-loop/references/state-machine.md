# 状态机与节点职责

## 计划状态

| 状态 | 含义 | 允许的下一步 | 禁止 |
| --- | --- | --- | --- |
| `idea` | 只有问题或方向，不足以执行 | context audit | 写结果或启动 runner |
| `context_audit` | 已读取当前状态、ADR、证据和代码 | grilling | 直接冻结 |
| `grilling` | 用户决策和事实核对仍在展开 | design 或回到 idea | 把未答问题写成已确认 |
| `draft` | 草稿协议已保存，尚未稳定登记 | grilling 或 openspec_proposed | 执行 |
| `design_only` | 设计已写且用户暂不执行；可已有 OpenSpec change | awaiting_user 或 openspec_proposed | GPU、结果 |
| `awaiting_user` | 需要用户确认关键取舍或执行权 | design 或 openspec_proposed | 代替用户决定 |
| `openspec_proposed` | change 已创建，合同尚未验证 | openspec_validated 或 design | 执行 |
| `openspec_validated` | proposal/spec/design/tasks 校验通过 | frozen 或 design_only | 执行 |
| `frozen` | 设计已确认，协议内容和 hash 固定；运行授权独立记录 | 已授权后 preflight | 未授权运行或无记录改协议 |
| `active` | 该计划至少有一个 run 正在运行 | completed/review/blocked | 更换冻结语义 |
| `completed` | 该计划的 run 已完成但尚未完成复核 | reproducibility_review | 直接下方向结论 |
| `superseded` | 被新协议或新判决替代 | 仅供历史追溯 | 重新当作 active |
| `abandoned` | 明确放弃，记录原因 | 未来新 change | 复用旧 run 身份 |
| `no_active_plan` | 当前没有未结束计划 | next_cycle | 假装存在执行任务 |

## 运行状态

运行状态属于 `PROGRESS.md` 的 run 条目，不能用计划状态代替：

| 运行状态 | 含义 | 允许的下一步 |
| --- | --- | --- |
| `not_started` | 已登记但没有启动 runner | preflight |
| `preflight` | 廉价 kill、资源和语义检查中 | running 或 blocked |
| `running` | runner 正在执行 | checkpoint/completed/interrupted/blocked |
| `checkpointed` | 已留下可恢复进度 | resume/running/blocked |
| `interrupted` | 进程退出但原因可核查 | resume/blocked/invalid-review |
| `blocked` | 外部资源或内部错误阻止推进 | 修复后回到 preflight，或 abandoned |
| `completed` | 输出完整生成，尚未完成科学复核 | reproducibility_review |
| `invalid` | 完整性、身份或语义失败 | 修复后新 run |

## 计划与运行的映射

| 计划状态 | 允许的 run 状态 | 说明 |
| --- | --- | --- |
| `draft`, `grilling` | `not_started` | 保存草稿路径和未答问题；可暂无 change ID |
| `design_only`, `awaiting_user`, `openspec_proposed`, `openspec_validated` | `not_started` | 可登记和验证，不能执行 |
| `frozen` | `not_started`；已有执行授权后可为 `preflight`, `blocked` | 可以冻结但暂不运行 |
| `active` | `preflight`, `running`, `checkpointed`, `interrupted`, `blocked`, `completed`, `invalid` | 至少一个 run 已开始，后续 run 可处于 preflight |
| `completed` | `completed`, `invalid` | 所有 run 已结束，等待或完成复核 |
| `superseded`, `abandoned` | 不得新建 run | 历史状态；新问题建新 change |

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

## 正常路径

```text
idea -> context_audit -> grilling -> design_only/awaiting_user
     -> openspec_proposed -> openspec_validated -> frozen -> preflight
     -> active -> completed -> reproducibility_review -> direction_update
     -> next_cycle
```

`draft`/`grilling` 阶段的条目可以暂无 change ID，以已有协议文件保存未决问题；稳定后登记。设计确认、协议冻结、运行授权分别记录。用户说“开始设计但不要做”时可以登记/确认/冻结设计，但不能启动 run。若关键假设改变，旧 change 标 `superseded` 并创建新 change，不在旧结果上覆盖。

研究方向本身不在这条路径上，它先于任何计划：提出或改变方向时先查文献（[research-grill](../../research-grill/SKILL.md#方向转变先过文献关)），`freeze` 和 `direction` 两条命令在落档时核对。

## 并行实验

`ACTIVE_PLAN.md` 是唯一计划索引，但可以包含多个未结束条目；每个条目有独立 `experiment_id`、OpenSpec change、状态和用户决策。`CURRENT.md` 的 `current_plan` 指当前最需要推进的主条目，`active_changes` 可列出并行 change。每个并行条目必须拥有独立 run ID、输出目录、manifest、日志、代码/data/environment hash；共享资源只能通过显式锁和相同 hash 复用。不能用一个模糊的“当前实验”代表多个 runner。

## 结果分支

- `supported`：预注册主判决通过，限制和范围已写明。
- `bounded`：只在模型/任务/预算/候选域等明确范围成立。
- `refuted`：预注册反证条件满足，保留负结果并考虑 ADR。
- `inconclusive`：统计功效或数据质量不足，不等于支持或否定。
- `invalid`：输出错配、代码语义错误、身份不一致或完整性失败；先修复/重跑，不能作为负结果。
- `superseded`：旧结果仍是真实观察，但已被更高质量或更近协议替代。
