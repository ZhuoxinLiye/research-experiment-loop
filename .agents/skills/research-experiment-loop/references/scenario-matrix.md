# 场景分叉矩阵

每一行是一个出过问题、或推导流程时发现会出问题的分叉：遇到左边的场景，判定是什么，必须做什么，不得做什么。OOM、并行所有权、登记工具故障等行是从失败模式推导的补充，不代表它们在每个项目里都发生过。项目自己的分叉事件记在 [history-audit.md](history-audit.md)。

| 场景 | 判定 | 必须动作 | 不得做 | 依据 |
| --- | --- | --- | --- | --- |
| 首次安装、接管已有项目或修改项目配置 | 初始化 | 先检测事实，只问需要用户决定的设置；答案和用户原话写入 PROFILE.md；运行自检 | 把能查到的事实问给用户；把未回答写成已同意；移动、改名或补写已有结果 | [`research-init`](../../research-init/SKILL.md) |
| 用户说术语太多或听不懂 | grill 暂停并重述 | 先回顾已定背景；将缩写、内部代号和统计词逐一翻译；按问题依赖关系重新组织 | 只替换一两个词后继续堆问题 | [`research-grill`](../../research-grill/SKILL.md) |
| 文献调研、先例核查、精读论文 | 非实验循环 | 用 research-literature-claims / research-close-reading：全文取自 `scripts/literature/fetch_paper.py`，原句带编号并过 `check_quotes.py`，登记阅读范围 | 用摘要或网页转述工具的回答下结论；把“未找到”写成“没有”；登记实验 | [`research-literature-claims`](../../research-literature-claims/SKILL.md) |
| 只做方向综述/已有结果报告 | 非实验循环 | 读 CURRENT/DIRECTION/claims，报告证据 | 新建登记或启动 run | [`document-contracts.md`](document-contracts.md) |
| 设计但用户说不要执行 | `design_only` / `awaiting_user` | 写 ACTIVE_PLAN、登记和决策日志 | GPU、结果目录、hook | [`state-machine.md`](state-machine.md) |
| 用户否决或改变假设 | `superseded` 或回到 grilling | 保留旧设计，记录理由，必要时新 change | 覆盖旧协议/结果 | [`research-grill`](../../research-grill/SKILL.md) |
| 提出、完善或讨论研究方向转变，包括用户临时提出的想法 | 回到 grilling，文献关必做 | 话题一出现就按 research-literature-claims 派发问题导向检索，查先例、不利结果、简单基线、已发表主张间的矛盾和未检验的通行前提；检索回来之前的判断明说是“未查文献的初步看法”；综述通过 `check_synthesis.py`；设计的“先例”一节链接综述并写明因此改了什么 | 只凭用户说法和本仓库结果定方向；检索回来之前下“可行/不可行/已有人做过”的结论或写进方向页；只找支持当前观点的文献；用未核对的线索支撑方向决定；先冻结或运行、后补文献 | [`research-grill`](../../research-grill/SKILL.md#方向转变先过文献关) |
| 一次结果出来后想转向、停止或重开一条路线 | 同上；这次结果只是检索的起点 | 报告只写这次运行观察到了什么和适用范围；方向结论等文献检索回来再写；改方向页后运行 `research_state.py direction` 说明文献依据 | 把单次结果直接写成“这条路线不行/可行”并记入 DIRECTION、CLAIMS 或决定记录 | [`research-grill`](../../research-grill/SKILL.md#方向转变先过文献关) |
| 声称“没有改变方向”以免查文献 | 需要可核对的依据 | 冻结时指明沿用哪个此前的计划或方向页（`--same-direction-as`），它必须已有综述或用户的跳过决定；研究问题或论文定位变了就按方向转变处理 | 对从未查过文献的方向声明“沿用”；改了研究问题仍声明没有改变 | [`state-machine.md`](state-machine.md#事件与命令) |
| 已有登记（change） | 继续还是新建 | 对比 decision problem、数据口径、hash 和状态 | 盲目 new 或混用不同 change | [`openspec-contract.md`](openspec-contract.md) |
| 代码/协议语义不一致 | `invalid` 或 `bounded` | 记录语义审计、修复、重新验证/新 run | 用结果掩盖 bug | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 登记工具或模板不可用 | `blocked` | 记录命令、错误和恢复条件 | 用临时文档假装注册成功 | [`openspec-contract.md`](openspec-contract.md) |
| GPU 被占用/资源不足 | `blocked` | 记录资源观察、等待或换资源方案 | 抢占/杀外部任务 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 小样本试跑后启动长 runner | `checkpointed`/`running` | 用 `research_run_support.py exec` 启动，监控 PID、日志、产物和 resume command | 直接启动登记的命令，让结束状态无人记录；重复启动已完成 runner | [`execution-and-reproducibility.md`](execution-and-reproducibility.md#启动与结束) |
| 运行在无人看管时结束（夜间、会话已关、换了代理） | 由进程自己记录 | `exec` 在进程结束时记下退出状态并重新校验；下一个会话先看 `research_context.py` 的“需要处理”，逐项处理后再开始新工作 | 凭印象补写状态；跳过清单直接开始新实验 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md#启动与结束) |
| 记录为 running 的运行，进程已经不在 | 状态未知，先查证 | 看日志和产物，做完整性检查，再用 `checkpoint` 记为 `completed`、`interrupted` 或 `invalid` | 直接改成 completed；重新启动而不检查已有产物 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md#启动与结束) |
| OOM/中断/partial output | `interrupted` | 保存 partial、stderr，先做完整性检查再恢复 | 把 partial 纳入统计 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 输出文件缺失、重复、行数错、key 错配 | `invalid` | 停止解释，定位数据/evaluator/export bug | 补行后静默合并 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 结果存在但 code/config hash 不同 | 新 run 或 `invalid` | 分离身份，按合同重新跑/标记不可比 | 覆盖 manifest | [`document-contracts.md`](document-contracts.md) |
| 预注册分支没有覆盖结果 | `inconclusive` / design defect | 记录未识别结果，回到 grill 再决定 | 事后挑最接近的分支 | [`grilling`](../../grilling/SKILL.md) |
| 指标显著但机制指标不支持 | `bounded` 或 `inconclusive` | 区分 endpoint 与 mechanism claim | 自动宣称机制成立 | [`result-brief-template.md`](result-brief-template.md) |
| endpoint 变化但小于预设阈值，或各种子方向不一致 | `inconclusive`/`bounded` | 报效应大小和种子间的差异，判断加样本还是换一个更强的干预 | 写“稳定提升” | [`result-brief-template.md`](result-brief-template.md) |
| 负结果 | `refuted` 或 `bounded` | 更新 CLAIM/ADR，写停止条件和范围 | 只保留好看的格子 | [`document-contracts.md`](document-contracts.md) |
| 结果无效 | `invalid` | 修复协议/实现，重新 register/run | 当作负结果或支持 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 结果被更高质量结果替代 | `superseded` | 两份结果保留，更新链接和当前判决 | 删除旧证据 | [`document-contracts.md`](document-contracts.md) |
| 需要长期记忆的停止/冻结/范围决定 | ADR | 新建或 supersede ADR，链接证据 | 把 ADR 当实验协议 | [`ADR format`](../../domain-modeling/ADR-FORMAT.md) |
| 只需可逆实现调整 | 普通 change/task | 更新登记的 task 和测试 | 滥建 ADR | [`ADR format`](../../domain-modeling/ADR-FORMAT.md) |
| 跨对话/主机交接 | handoff checkpoint | 写 PID、命令、日志、产物和 resume action | 依赖聊天记忆 | [`handoff skill`](../../handoff/SKILL.md) |
| 文档冲突或未纳入 Git | reconcile blocked | 留冲突记录、检查 tracking 和导航 | 静默选一份 | [`reconcile skill`](../../research-experiment-reconcile/SKILL.md) |
| 状态页之间对不上（状态、主计划、主运行） | 推导字段过期 | `research_state.py sync`；它修不了的才逐项判断 | 逐页手改同一个事实 | [`state-machine.md`](state-machine.md#事件与命令) |
| 状态页越写越长，开头被旧记录淹没 | 正文超出预算 | 已结束的计划 `archive`；旧正文 `rotate` 到 `docs/research/history/`；正文只写现在成立的内容 | 在页面末尾继续追加带日期的记录；删除旧事实而不留出处 | [`document-contracts.md`](document-contracts.md#页面长度) |
| 一轮工作准备结束 | 收尾检查 | `research_context.py --pending` 输出“无”，或向用户说明剩余事项为什么留着 | 留下未记录的运行、未复核的计划或不通过的校验而不说明 | [`research-experiment-loop`](../SKILL.md#收尾) |
| 离线分析、无需 GPU | 仍需登记 | 走同一 protocol/manifest/review，资源写 `cpu/offline` | 因无 GPU 跳过复现审计 | [`execution-and-reproducibility.md`](execution-and-reproducibility.md) |
| 多实验并行 | 多个 change/run | ACTIVE_PLAN 分条目，分别记录锁、hash、run、产物 | 共用模糊的 active plan | [`state-machine.md`](state-machine.md) |
