# 项目配置参考

项目配置是 `docs/research/PROFILE.md` 顶部的一段 YAML。它记录这个项目怎样使用科研技能。技能和脚本只读它；写入由 `scripts/ops/research_init.py` 完成，通常通过 `research-init` 技能。

修改配置的方法是重新运行初始化，而不是直接改文件：

```bash
python3 scripts/ops/research_init.py apply --defaults --set literature_gate=false
```

或者准备一个答案文件，把用户的原话一起记下来：

```yaml
literature_gate: false
decisions:
  literature_gate: "用户 2026-02-01：这个项目先不查文献"
```

```bash
python3 scripts/ops/research_init.py apply --answers answers.yaml
```

重新运行只更新配置和 `AGENTS.md` 里由本套件管理的那一段；已有的状态文档不动。每次修改在页面的“决定记录”里追加一行，旧记录保留。

## 字段

| 字段 | 取值 | 默认 | 作用 |
| --- | --- | --- | --- |
| `mode` | `new`、`adopt` | 仓库里已有结果时为 `adopt` | 只影响初始化时写下的第一个“下一步”：新项目是提出第一个问题，接管是盘点已有结果 |
| `registration` | `plain`、`openspec` | 找到 OpenSpec 命令行时为 `openspec` | 登记用什么创建和校验。两种方式目录结构相同 |
| `navigation` | `none`、`gitbook` | `docs/SUMMARY.md` 是本套件的导航脚本生成的时为 `gitbook`，否则 `none` | 是否生成并校验 GitBook 导航 |
| `language` | `zh`、`en` | `zh` | 生成的状态文档、登记模板、`AGENTS.md` 段落和脚本输出的语言 |
| `minimum_reproducibility` | `R0` 到 `R3` | `R1` | 已完成的计划至少要达到的复现等级 |
| `experiment_log_hook` | `true`、`false` | `experiment_logs/experiment.md` 是日志索引脚本维护的时为 `true`，否则 `false` | 是否要求代理在写入结果后运行日志索引脚本 |
| `commit_guard` | `true`、`false` | `false` | 是否把提交前检查设为 Git 钩子 |
| `literature_gate` | `true`、`false` | `true` | 方向转变时是否必须先查文献 |
| `python` | 解释器 | `python3` | `AGENTS.md` 段落和提示命令里使用的解释器 |
| `compute` | 文字 | 检测到的 CPU、GPU 和是否与他人共用 | 写给代理看的计算环境和共用约束 |
| `execution_authorization` | 文字 | 每次运行前由用户明确授权 | 谁能授权执行，授权覆盖什么 |
| `default_budget` | 文字 | 未设定 | 一次授权默认的资源上限 |
| `independent_review` | 文字 | 由没有参与运行的代理或会话从原始产物重算 | 什么算独立复核 |

另外四个字段由脚本维护：`suite`、`suite_version`、`initialized`、`last_updated`。

答案文件里还可以写 `research_question`。它不进入配置，只在第一次生成 `DIRECTION.md` 时使用。

## 各字段具体改变什么

**`registration`**

- `plain`：用 `python3 scripts/ops/research_register.py new <id>` 生成四份带占位的模板，`check <id>` 做结构检查，`digest <id>` 计算冻结用的摘要。校验命令对已索引的登记做同样的结构检查：要求条目有场景，有 SHALL 或 MUST，任务是可勾选的条目，没有未填的占位。状态是 `openspec_proposed` 或 `awaiting_user` 的登记还没写完，不做这项检查。
- `openspec`：校验命令对已索引的登记调用 `openspec validate <id> --type change --strict`，同样跳过上面两种状态。需要安装 OpenSpec 命令行。
- 两种方式的目录都是 `openspec/changes/<id>/`，字段名也相同。按模板填好的轻量登记可以通过 OpenSpec 的严格校验，所以从 `plain` 换到 `openspec` 不需要迁移。

**`minimum_reproducibility`**

已完成的计划如果复现等级低于这个值，校验不通过，除非条目里有 `reproducibility_exception_ref`，指向保存了用户例外决定的文件。四个等级的含义见 `.agents/skills/research-experiment-loop/references/execution-and-reproducibility.md`。

**`literature_gate`**

打开时（默认）：

- `AGENTS.md` 里多一段“提出或改变研究方向时”，要求方向话题一出现就查文献，查完之前只给初步看法；
- 冻结设计（`research_state.py freeze`）和改动方向页之后（`research_state.py direction`）都必须说明文献依据，三选一：综述、用户决定跳过的记录、或声明没有改变方向。综述由 `scripts/literature/check_synthesis.py` 检查；声明“没有改变方向”要求被沿用的方向已有综述或跳过决定；
- 会话开头的摘要里有一行“方向的文献依据”。

关闭表示用户对这个项目做了长期跳过的决定：上面三项都不再要求，两条命令不带文献参数即可。此后方向性的设计仍然要标“文献未核查”，这一点由技能执行。轻量登记的模板在两种情况下都要求“先例”一节不能留空。

**`experiment_log_hook`**

打开后，`AGENTS.md` 段落要求代理在写入 `experiment_logs/` 之后运行 `scripts/hooks/experiment_log_hook.py`。它为 `experiment_logs/` 下每个顶层条目维护一条索引：首次记录的时间、代理和对话、manifest 里的运行身份、报告摘录。它不移动、不改名、不删除任何东西。用 `research_run_support.py exec` 启动的运行在结束时会自动执行它；其他自动运行的方法见 `scripts/hooks/README.md`。

**`commit_guard`**

打开后，初始化把 `git config core.hooksPath` 设为 `scripts/hooks/git`，每次提交前运行 `scripts/ops/check_research_commit.py --documents`。它检查将要提交的内容：已索引的计划或运行不能消失，日志索引条目不能消失，不能引入失效的证据链接，运行索引要和 manifest 同步。提交涉及研究状态（`docs/research/`、`openspec/changes/` 或运行的 manifest）时，它还对工作区运行一遍文档校验，不通过就拦下提交；只改代码的提交不受文档状态影响。如果仓库已经设置了别的钩子目录，初始化不会改它，只提示你在自己的钩子里调用这个脚本。关闭这项设置不会自动取消钩子，需要你运行 `git config --unset core.hooksPath`。

Git 钩子对谁提交、用哪个代理都生效，所以它是不依赖代理的最后一道检查。建议多人或多代理共用的仓库打开它。

**`navigation`**

`gitbook` 时，校验命令检查 `docs/` 和 `experiment_logs/` 下的 `SUMMARY.md` 是否与当前文档一致；`python3 scripts/gitbook/generate_navigation.py` 重新生成它们。

生成脚本只重写它自己生成的 `SUMMARY.md`。遇到手写的 `SUMMARY.md` 它会保留原文件并报错；确认要让它接管时加 `--adopt`。出于同样的原因，仓库里有手写的 `docs/SUMMARY.md` 时，初始化推荐的是 `none`。

**`python`**

只影响写给代理看的命令文字。提交前钩子用环境变量 `RESEARCH_LOOP_PYTHON` 选择解释器。

## 没有配置文件的项目

仓库里没有 `PROFILE.md` 时，脚本按下面的方式处理，让在配置出现之前就使用这套流程的项目保持原样。可选功能是否在用，看的是它们维护的文件，不看脚本是否存在（安装时脚本总是全部复制）：

- 登记按 `openspec` 处理；
- 文献关按开启处理；
- `docs/SUMMARY.md` 是导航脚本生成的，才校验导航；
- `experiment_logs/experiment.md` 是日志索引脚本维护的，才认为日志索引已启用；
- 不检查最低复现等级。

校验命令会给出一条提示，建议运行初始化把这些做法记录下来。

## 会话开头看到的内容

`python3 scripts/ops/research_context.py` 的输出以配置摘要开头，接着是当前焦点：

```text
配置  登记=轻量；导航=无；日志钩子=关；文献关=开；最低复现等级=R1
执行授权规则  每次运行前由用户在对话中明确授权；……
默认预算  未设定；每次授权时写明
独立复核  由没有参与该次运行的代理或会话，从原始产物独立重算主要指标
计算环境  ……
校验命令  python3 scripts/ops/check_research_docs.py
当前无活动计划
用 research-experiment-plan 技能提出第一个研究问题
方向的文献依据  尚无记录；提出或改变方向时先查文献，结论在此之前只算初步看法
需要处理  无
```

技能里说的“项目的校验命令”“钩子命令”，以这里输出的为准。

最后一项“需要处理”每次都重新查，不靠谁记得。它会列出：校验不通过的地方；记录为运行中、但进程已不在本机的运行；运行都已结束、还没复核的计划；属于活动计划却没进运行索引的运行；已结束还留在活动索引的计划；正文超出长度预算的页面。`python3 scripts/ops/research_context.py --pending` 只输出这份清单，有剩余事项时退出码为 1。
