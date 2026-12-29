# 场景分叉矩阵

每一行是一个出过问题、或推导流程时发现会出问题的分叉：遇到左边的场景，判定是什么，必须做什么，不得做什么。

| 场景 | 判定 | 必须动作 | 不得做 | 依据 |
| --- | --- | --- | --- | --- |
| 首次安装、接管已有项目或修改项目配置 | 初始化 | 先检测事实，只问需要用户决定的设置；答案和原话写入 PROFILE.md | 把能查到的事实问给用户；把未回答写成已同意；改动已有结果 | [`research-init`](../../research-init/SKILL.md) |
| 用户说术语太多或听不懂 | grill 暂停并重述 | 回顾已定背景，逐一翻译术语，按依赖重排问题 | 换一两个词后继续堆问题 | [`research-grill`](../../research-grill/SKILL.md) |
| 文献调研、先例核查、精读论文；只做方向综述或已有结果报告 | 非实验循环 | 用文献技能或直接读 CURRENT/DIRECTION/claims 报告证据 | 用摘要转述下结论；新建登记或启动 run | [`research-literature-claims`](../../research-literature-claims/SKILL.md) |
| 设计但用户说不要执行 | `design_only` | 写 ACTIVE_PLAN、登记和决策日志 | GPU、结果目录、hook | [`state-machine.md`](state-machine.md) |
| 用户否决或改变假设 | `superseded` 或回到 grilling | 保留旧设计，记录理由，必要时新 change | 覆盖旧协议/结果 | [`research-grill`](../../research-grill/SKILL.md) |
| 讨论新方向，或一次结果后想转向、停止、重开路线 | 讨论自由；落档前过文献关 | 改 DIRECTION 或冻结改方向的设计之前查文献（或记录用户跳过），然后 `research_state.py direction`；声称“沿用方向”要指明沿用谁 | 把未查文献的方向结论写进 DIRECTION、CLAIMS 或决定记录 | [`research-grill`](../../research-grill/SKILL.md#方向转变先过文献关) |
| 已有登记（change） | 继续还是新建 | 对比决策问题、数据口径、hash 和状态 | 盲目新建或混用不同 change | [`openspec-contract.md`](openspec-contract.md) |
| 登记工具或模板不可用；GPU 被占用 | `blocked` | 记录命令/错误/资源观察和恢复条件 | 用临时文档假装登记成功；抢占外部任务 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 启动长 runner；运行在无人看管时结束；记录为 running 但进程已不在 | 由 `exec` 记录 | 用 `research_run_support.py exec` 启动；下个会话先处理“需要处理”；进程不在时查日志和产物再 `checkpoint` | 直接启动登记命令；凭印象改成 completed；不查产物就重跑 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md#启动与结束) |
| OOM/中断/partial output | `interrupted` | 保存 partial 和 stderr，完整性检查后再恢复 | 把 partial 纳入统计 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 输出缺失、重复、key 错配；代码/协议语义不一致 | `invalid` | 停止解释，定位并修复，重新登记或运行 | 当作负结果或支持；补行后静默合并 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 结果存在但 code/config hash 不同 | 新 run 或 `invalid` | 分离身份，重跑或标记不可比 | 覆盖 manifest | [`document-contracts.md`](document-contracts.md) |
| 预注册分支没有覆盖结果 | 设计缺陷 | 记录未识别结果，回到 grill | 事后挑最接近的分支 | [`grilling`](../../grilling/SKILL.md) |
| endpoint 变化但机制指标不支持，或小于阈值、种子间不一致 | `bounded` / `inconclusive` | 区分 endpoint 与机制主张；判断加样本、换更强干预还是 `extend` | 自动宣称机制成立 | [`result-brief-template.md`](result-brief-template.md) |
| 负结果；被更高质量结果替代 | `refuted` / `superseded` | 更新 CLAIM/ADR，两份结果都保留 | 只保留好看的格子；删除旧证据 | [`document-contracts.md`](document-contracts.md) |
| 需要长期记忆的停止/冻结/范围决定 | ADR | 新建或 supersede ADR，链接证据 | 把 ADR 当实验协议；为可逆调整建 ADR | [`ADR format`](../../domain-modeling/ADR-FORMAT.md) |
| 跨对话/主机交接 | handoff | 写 PID、命令、日志、产物和恢复动作 | 依赖聊天记忆 | [`handoff skill`](../../handoff/SKILL.md) |
| 文档冲突或未纳入 Git；状态页之间对不上 | reconcile | 先 `research_state.py sync`，修不了的留冲突记录 | 静默选一份；逐页手改同一事实 | [`reconcile skill`](../../research-experiment-reconcile/SKILL.md) |
| 状态页越写越长 | 正文超出预算 | 已结束计划 `archive`，旧正文 `rotate` | 末尾追加带日期的记录 | [`document-contracts.md`](document-contracts.md#页面长度) |
| 一轮工作准备结束 | 收尾检查 | `research_context.py --pending` 为“无”，或说明剩余事项 | 留下未记录的运行或不通过的校验 | [`research-experiment-loop`](../SKILL.md#收尾) |
| 离线分析、无需 GPU；多实验并行 | 仍需登记 | 同一套 protocol/manifest/review；并行时分条目、分 run | 跳过复现审计；共用模糊的 active plan | [`state-machine.md`](state-machine.md) |
