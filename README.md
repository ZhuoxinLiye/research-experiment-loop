# Research Experiment Loop

[English](README.en.md)

一套给 AI 编码代理用的科研实验流程：一组技能，加上检查这些技能是否被遵守的脚本。面向计算机方向、用代理跑实验和读论文的研究者。在 Claude Code 和 Codex 上用过；规则写在 `AGENTS.md` 和技能文件里，检查靠 Python 脚本和 Git，不依赖哪一个代理的专有功能。

它管的是过程，不是内容：研究问题、取舍和结论由你决定，代理负责查事实、写记录、跑你批准的实验。

## 它防的是哪些事

| 没有流程时常见的情况 | 这套流程怎么处理 | 靠什么保证 |
| --- | --- | --- |
| 你说“先设计，别跑”，换一个会话后实验被跑了 | 设计确认、协议冻结、执行授权分开记录，每项都指向保存下来的原话 | 校验脚本拒绝；运行辅助脚本拒绝创建运行 |
| 看到结果以后改了阈值、指标或对照 | 冻结时给协议算一个摘要，之后任何改动都对不上 | 校验脚本 |
| 说不清一个数字是哪份代码、配置和数据跑出来的 | 每次运行有身份记录和源码快照 | 运行辅助脚本生成，校验脚本检查字段 |
| “脚本正常退出”被当成“结论成立” | 结果先由独立重算核对，复现分四个等级；无效结果和负结果分开 | 校验脚本检查报告存在和等级；重算本身由你的脚本完成 |
| 新会话把旧计划当成当前计划，或者找不到上次做到哪 | 每类事实只有一个存放位置；会话开头一条命令给出当前焦点和下一步；结束的条目移入归档 | 校验脚本，可选的提交前检查 |
| 同一个状态写在几页里，改了一页忘了另一页 | 一个事件一条命令：计划和运行各有一个存放位置，其余各页的字段由脚本推导；写完自动校验，校验不过就撤回 | 状态命令、校验脚本 |
| 实验夜里跑完，没人更新状态，也没人校验 | 运行由一条看管命令启动，进程结束时它自己记下结果并重新校验；下个会话开头列出上次没做完的事 | 运行辅助脚本；会话开头的清单；可选的提交前检查 |
| 状态页越写越长，开头的当前事实被旧记录淹没 | 结束的计划一条命令移入归档，旧正文一条命令移入历史快照；页面超出长度预算时提示 | 校验脚本提示（不报错）；正文写什么由技能约束 |
| 改研究方向时只凭自己的结果，或一个临时的想法 | 方向话题一出现就查文献，查完之前只给初步看法；改方向页和冻结设计时必须说明文献依据；综述要回答五个问题、至少读过三篇正文，引文逐句回查 | 综述检查和引文回查脚本、状态命令、校验脚本；讨论中是否先查，由每个代理都会读到的 `AGENTS.md` 规则约束，脚本看不到对话 |
| 代理用内部代号和术语连续提问 | 提问规则：术语先解释，每个问题给出推荐答案和后果 | 技能约束，没有脚本检查 |
| 代理为了显得严谨，把每个可能的因素都变成一个消融实验，数字和结论前堆满边界条件，探索分叉多、推进慢 | 设计围绕一个主比较；混杂先分诊，只有可能翻转主判决的才加控制，额外控制条件默认最多一个；数字直接报，区间统计按需；下一步优先更大胆的假设 | 登记模板提示；其余技能约束 |

最后一列是实话：有脚本的地方，违反规则会报错；只写“技能约束”的地方，取决于代理是否照技能做。完整的对应关系见 [设计原则](docs/design-principles.md)。

## 快速开始

需要 Python 3.10 以上、PyYAML 和 Git。

```bash
git clone https://github.com/ZhuoxinLiye/research-experiment-loop.git
python3 research-experiment-loop/install.py --target /path/to/your/project
```

安装只复制技能和脚本，并在 `.research-loop/installed.json` 里记下装了哪些文件（请把它和这些文件一起提交，以后升级靠它判断哪些文件你改过）；它不写任何研究文档，也不改 Git 设置。然后在你的项目里打开代理，说：

> 初始化科研流程

代理会按 `research-init` 技能先检测仓库和机器的情况，再问你五件需要你决定的事（新项目还是接管已有结果、实验怎样登记、谁能授权执行、什么算独立复核、改方向前是否必须查文献），每件都带推荐答案。你也可以回答“全部按推荐”。答案和你的原话写进 `docs/research/PROFILE.md`，之后所有技能都读它。

不经过代理也可以初始化：

```bash
cd /path/to/your/project
python3 scripts/ops/research_init.py detect          # 只读：检测到了什么，推荐什么
python3 scripts/ops/research_init.py apply --defaults
python3 scripts/ops/research_init.py selfcheck       # 证明这份安装会拒绝三类违规
```

## 先看一个完整的例子

```bash
python3 examples/toy-standardization/run_example.py
```

它在一个临时目录里新建项目，把一个几秒钟就能跑完的小实验从头走到尾：安装、初始化、登记、过早启动被拒绝、冻结、授权、运行、独立重算、写报告、归档。只用 CPU。说明见 [示例](examples/toy-standardization/README.md)。

## 一轮实验怎么走

| 步骤 | 技能 | 留下什么 | 过不去的情况 |
| --- | --- | --- | --- |
| 把问题打磨成可以被否定的设计 | `research-experiment-plan`、`research-grill` | 设计草稿、用户决定的原话 | 关键取舍没有答案 |
| 方向转变时查文献 | `research-literature-claims` | 主张卡、综述 | 引文在全文里找不到 |
| 登记并冻结协议 | `research-experiment-register` | `openspec/changes/<id>/`、协议摘要 | 模板有未填项；设计未经确认 |
| 运行 | `research-experiment-run` | 运行身份、源码快照、检查点 | 没有执行授权；协议在冻结后变过 |
| 复核 | `research-experiment-review` | 独立重算记录、运行报告 | 达不到项目的最低复现等级 |
| 对齐状态 | `research-experiment-reconcile` | 更新后的当前状态、主张、归档 | 文档之间互相矛盾 |
| 换会话或换机器 | `handoff` | 交接包 | — |

`research-experiment-loop` 是入口，按你这次要做的事选其中一步。

## 不依赖哪一个代理

流程里需要“自动发生”的事，都挂在任何代理都会经过的三个地方，不用某个客户端的钩子功能：

| 触发点 | 做什么 | 命令 |
| --- | --- | --- |
| 实验进程自己 | 启动前记下进程，结束时记下结果、重新校验文档、更新日志索引；没有代理在场也照做 | `research_run_support.py exec --run <运行目录>` |
| 每个代理都要调用的脚本 | 改状态的命令写完就校验，不过就撤回；会话开头列出没做完的事；收尾时再查一遍 | `research_state.py …`、`research_context.py`、`research_context.py --pending` |
| Git 提交 | 提交涉及研究状态时校验文档，不通过就拦下（可选，初始化时开启） | `scripts/hooks/git/pre-commit` |

代理要做的只有两件：按 `AGENTS.md` 在会话开头和收尾各运行一条命令，用命令而不是手改来变更状态。`research_context.py --pending` 有剩余事项时退出码为 1，可以接到调度器、CI 或任何客户端自己的钩子上。

## 装进项目的东西

- 技能，放在 `.agents/skills/`，并链接到 `.claude/skills/`：
  - 流程：`research-init`、`research-experiment-loop`、`-plan`、`-register`、`-run`、`-review`、`-reconcile`、`handoff`、`research-cloud-writeback`
  - 讨论与记录：`research-grill`、`grilling`、`grill-with-docs`、`domain-modeling`
  - 文献：`research-literature-claims`、`research-close-reading`
- 脚本：
  - `scripts/ops/research_context.py`：会话开头读取项目配置、当前焦点和下一步，并列出上次没做完的事；`--pending` 只列后者
  - `scripts/ops/research_state.py`：改状态的命令（纳入索引、冻结、授权、完成、归档、换焦点、声明方向的文献依据等），同步各页并校验
  - `scripts/ops/check_research_docs.py`：校验状态文档、登记、运行记录和归档
  - `scripts/ops/research_init.py`：检测、写入配置、自检
  - `scripts/ops/research_register.py`：不依赖 OpenSpec 的登记、检查和协议摘要
  - `scripts/ops/research_run_support.py`：运行身份、看管启动（`exec`）、检查点、漂移检测
  - `scripts/literature/fetch_paper.py`、`check_quotes.py`：取论文全文并加段落编号，回查引文
  - `scripts/literature/check_synthesis.py`：检查用于方向转变的文献综述
  - 默认不启用的三项：实验日志索引（`scripts/hooks/`）、提交前检查（`scripts/ops/check_research_commit.py`）、GitBook 导航（`scripts/gitbook/`）

初始化之后项目里会多出 `docs/research/` 下的七份文档（配置、当前状态、方向、计划索引、运行索引、主张、归档）、一份文献索引，以及 `AGENTS.md` 里由本套件管理的一段说明。没有 `CLAUDE.md` 时会创建一份只引用 `AGENTS.md` 的；`.gitignore` 会加上三行（文献全文缓存、未能写入的日志条目、`__pycache__`）。已有文件不会被覆盖。

## 可选的依赖

| 用途 | 需要 | 不装会怎样 |
| --- | --- | --- |
| 用 OpenSpec 登记 | [OpenSpec](https://github.com/Fission-AI/OpenSpec) 命令行 | 用轻量登记：目录结构相同，内置检查；以后装了可以直接切换 |
| 读论文 | Python 包 `beautifulsoup4`、`lxml`；`pdftotext`（poppler-utils） | 文献技能不能取全文 |
| 发布文档 | GitBook | 不生成导航 |

各项开关在 `docs/research/PROFILE.md`，字段说明见 [项目配置参考](docs/profile.md)。

## 已经验证的和没有验证的

- 自动测试覆盖脚本：校验规则、初始化、轻量登记、状态命令（含写入失败后的恢复和并行检查点）、运行身份与看管启动、会话开头的清单、提交前检查、日志索引、文献工具和综述检查（离线）、安装与升级、评测的判定脚本，以及上面那个从头到尾的示例。另有一组发布前检查：文档里的链接和脚本路径都存在，设计原则里的对照表与代码一致，仓库里没有个人路径。运行 `python3 -m pytest tests`。
- 没有自动验证的：代理是否真的按技能行事，包括讨论方向时是否先查文献、是否把初步看法说成结论。`evals/` 里有场景和判定脚本，需要用你自己的代理来跑，见 [evals/README.md](evals/README.md)。本仓库不附带任何代理的评测结果。
- 脚本查不了的：文献检索是否充分、阅读是否仔细；声明“没有改变方向”是否属实（脚本只核对被沿用的方向有文献依据、研究问题没有变）；绕开命令手写的冻结记录是否回答过文献关。
- 自动测试没有覆盖：`fetch_paper.py` 的联网下载（测试不访问网络；发布前手工取过一篇 arXiv 论文并回查引文），以及日志监视的 shell 包装脚本。
- 测试只在 Linux、Python 3.12 上运行过。脚本按 Python 3.10 的语法和标准库编写，但没有在 3.10、3.11、macOS 或 Windows 上实际运行。看管启动和并发写入的互斥用了 POSIX 的进程与文件锁接口；Windows 上有退路但没有试过。
- 文献工具对 arXiv 的 HTML 版本解析得最好；只有 PDF 的论文按页和文本块编号，较粗。

## 语言

技能正文是中文。把配置里的 `language` 设为 `en` 后，生成的状态文档、登记模板、`AGENTS.md` 段落和脚本输出是英文；技能正文目前没有英文版。

## 更多

- [设计原则](docs/design-principles.md)：每条规则防的是什么，靠什么检查
- [项目配置参考](docs/profile.md)
- [升级说明](docs/upgrading.md)：从 0.1 升级，以及以后怎样升级
- [更新记录](CHANGELOG.md)
- [参与贡献](CONTRIBUTING.md)

## 许可与致谢

MIT。`grilling`、`grill-with-docs`、`domain-modeling` 三个技能改编自 Matt Pocock 的 [skills](https://github.com/mattpocock/skills) 项目；登记目录沿用 OpenSpec 的结构，OpenSpec 的工具和文档不随本仓库分发。详见 [NOTICE](NOTICE)。
