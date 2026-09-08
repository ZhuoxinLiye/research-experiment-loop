# 场景分叉矩阵

审计窗口：2026-08-09 至 2026-09-07。可核对的任务 ID、时间、原话和材料见 [history-audit.md](history-audit.md)。矩阵同时包含历史实况与流程补充；OOM、并行所有权、CLI 故障等补充不冒充已发生的实验事实。

| 场景 | 判定 | 必须动作 | 不得做 | 证据 |
| --- | --- | --- | --- | --- |
| 用户说术语太多或听不懂 | grill 暂停并重述 | 先回顾已定背景；将缩写、内部代号和统计词逐一翻译；按问题依赖关系重新组织 | 只替换一两个词后继续堆问题 | [`research-grill`](../../research-grill/SKILL.md) |
| 只做方向综述/已有结果报告 | 非实验循环 | 读 CURRENT/DIRECTION/claims，报告证据 | 新建 OpenSpec 或启动 run | [`document-contracts.md`](document-contracts.md) |
| 设计但用户说不要执行 | `design_only` / `awaiting_user` | 写 ACTIVE_PLAN、OpenSpec 和决策日志 | GPU、结果目录、hook | [`state-machine.md`](state-machine.md) |
| 用户否决或改变假设 | `superseded` 或回到 grilling | 保留旧设计，记录理由，必要时新 change | 覆盖旧协议/结果 | [`research-grill`](../../research-grill/SKILL.md) |
| 已有 OpenSpec change | 继续还是新建 | 对比 decision problem、数据口径、hash 和状态 | 盲目 new 或混用不同 change | [`openspec-contract.md`](openspec-contract.md) |
| 代码/协议语义不一致 | `invalid` 或 `bounded` | 记录语义审计、修复、重新验证/新 run | 用结果掩盖 bug | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| CLI/template 不可用 | `blocked` | 记录命令、错误和恢复条件 | 用临时文档假装注册成功 | OpenSpec CLI `validate --strict` |
| GPU 被占用/资源不足 | `blocked` | 记录资源观察、等待或换资源方案 | 抢占/杀外部任务 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 长 runner 需要切换 agent | `checkpointed`/`running` | 监控 PID、日志、产物和恢复命令 | 重复启动已完成 runner | [`handoff`](../../handoff/SKILL.md) |
| OOM/中断/partial output | `interrupted` | 保存 partial、stderr，先做完整性检查再恢复 | 把 partial 纳入统计 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 输出文件缺失、重复、行数错、key 错配 | `invalid` | 停止解释，定位数据/evaluator/export bug | 补行后静默合并 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 结果存在但 code/config hash 不同 | 新 run 或 `invalid` | 分离身份，按合同重新跑/标记不可比 | 覆盖 manifest | [`document-contracts.md`](document-contracts.md) |
| 预注册分支没有覆盖结果 | `inconclusive` / design defect | 记录未识别结果，回到 grill 再决定 | 事后挑最接近的分支 | [`grilling`](../../../../.claude/skills/grilling/SKILL.md) |
| 指标显著但机制指标不支持 | `bounded` 或 `inconclusive` | 区分 endpoint 与 mechanism claim | 自动宣称机制成立 | [`result-brief-template.md`](result-brief-template.md) |
| endpoint 变化但 CI 跨零 | `inconclusive`/`bounded` | 报效应和 CI，检查功效和聚类单位 | 写“稳定提升” | [`result-brief-template.md`](result-brief-template.md) |
| 负结果 | `refuted` 或 `bounded` | 更新 CLAIM/ADR，写停止条件和范围 | 只保留好看的格子 | [`document-contracts.md`](document-contracts.md) |
| 结果无效 | `invalid` | 修复协议/实现，重新 register/run | 当作负结果或支持 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 结果被更高质量结果替代 | `superseded` | 两份结果保留，更新链接和当前判决 | 删除旧证据 | [`document-contracts.md`](document-contracts.md) |
| 需要长期记忆的停止/冻结/范围决定 | ADR | 新建或 supersede ADR，链接证据 | 把 ADR 当实验协议 | [`ADR format`](../../../../.claude/skills/domain-modeling/ADR-FORMAT.md) |
| 只需可逆实现调整 | 普通 change/task | 更新 OpenSpec task 和测试 | 滥建 ADR | [`ADR format`](../../../../.claude/skills/domain-modeling/ADR-FORMAT.md) |
| 跨对话/主机交接 | handoff checkpoint | 写 PID、命令、日志、产物和 resume action | 依赖聊天记忆 | [`handoff skill`](../../handoff/SKILL.md) |
| 文档冲突或未纳入 Git | reconcile blocked | 留冲突记录、检查 tracking 和 SUMMARY | 静默选一份 | [`reconcile skill`](../../research-experiment-reconcile/SKILL.md)、[H2](history-audit.md#h2矛盾结果与过期状态) |
| 离线分析、无需 GPU | 仍需 OpenSpec | 走同一 protocol/manifest/review，资源写 `cpu/offline` | 因无 GPU 跳过复现审计 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 多实验并行 | 多个 change/run | ACTIVE_PLAN 分条目，分别记录锁、hash、run、产物 | 共用模糊的 active plan | [`state-machine.md`](state-machine.md) |
