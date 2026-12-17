# 示例：一个小实验走完整个流程

*English summary: `run_example.py` creates a fresh project in a temporary directory and takes a tiny CPU-only experiment through the whole loop (install, initialize, register, be refused when starting too early, freeze, authorize, run under supervision, recompute independently, report, archive), using the same commands and documents a real project uses. The example's documents are in Chinese.*

```bash
python3 examples/toy-standardization/run_example.py                    # 在新的临时目录里运行
python3 examples/toy-standardization/run_example.py --workdir ~/demo   # 或者指定一个空目录
```

需要 Git、Python 3.10 以上和 PyYAML。只用 CPU，几秒钟。结束时打印项目所在的目录，可以进去看每一份文档。

## 实验本身

问题：最近质心分类器在使用前要不要先把特征标准化。可以被否定的版本是：只有当特征尺度不一致时，标准化才带来有实际意义的增益。

- 两种数据：一个无信息特征的标准差是其余特征的 10 倍（尺度不一致）；所有特征标准差相同（负对照）。
- 两种条件：原始特征、标准化特征，同一份数据，按种子配对。
- 20 个种子，对配对差值做自助重抽样得到 95% 区间。
- 判定规则在看到数据之前写好：区间下界高于 0.02 且对照的差值绝对值小于 0.02 才算支持。

这是演示流程用的例子，不是研究结论。设计里记录了示例用户决定跳过文献核查，并标明“文献未核查”。

## 脚本扮演的角色

脚本里没有任何绕过流程的捷径：每一步都调用装进项目里的脚本，写的都是真实项目会有的文档。状态页顶部的字段没有一处是手写的：计划的每个事件是一条 `research_state.py` 命令，运行由 `research_run_support.py exec` 启动并在结束时自己记录结果。它只代替了平时发生在对话里的两件事：

- 用户的决定，固定为“示例用户”的几句话，写进配置的决定记录和 `docs/research/decisions/`；
- 代理写在当前状态页正文里的那一两句话（每次整段替换，不追加）、运行报告和主张条目。

## 每一步发生了什么

| 步骤 | 做了什么 | 值得注意的输出 |
| --- | --- | --- |
| 1 安装 | `install.py` 把技能和脚本复制进新仓库，并把技能链接到 `.claude/skills` | 没有写任何研究文档 |
| 2 初始化 | 检测、写入配置和空的状态文档、自检 | 自检的六行 PASS：后四行是在临时副本里制造三类违规，并确认它们被拒绝 |
| 3 登记 | 生成模板，填入协议，用 `research_state.py add` 纳入索引（“只设计”） | 刚生成的模板过不了检查；此时启动运行被拒绝：协议未冻结 |
| 4 冻结 | `research_state.py freeze`：记录用户的设计确认，计算协议摘要 | 不说明文献依据时冻结被拒绝；示例用户决定跳过文献检索，这个决定被记录下来。冻结后把阈值从 0.02 改成 0.01，校验报告摘要不符；再次启动被拒绝：没有执行授权 |
| 5 授权 | `research_state.py authorize`：记录用户的执行授权和范围，提交 | — |
| 6 运行 | 建立运行身份，2 个种子试跑，再由 `research_run_support.py exec` 启动完整运行 | 进程结束时脚本自己把运行记为完成、把计划记为进行中并重新校验；此时“需要处理”清单列出这个计划：运行都已结束，计划仍记为 active，等待复核 |
| 7 独立重算 | `src/recompute.py` 只读原始产物，重算所有数字 | 17 项检查全部通过，最大差值为 0 |
| 8 复核与对齐 | 写运行报告和复现记录，`research_state.py complete`，更新主张表 | 对照里有一个很小但区间不含 0 的差值，报告如实记录了它 |
| 9 归档 | `research_state.py archive`：计划和运行原样移入归档，当前状态回到“无活动计划” | `research_context.py --experiment toy-standardization` 仍能查到它；收尾检查输出“需要处理  无” |

## 之后可以看的文件

在示例项目里：

- `docs/research/PROFILE.md`：配置和每项决定的来源。
- `openspec/changes/toy-standardization/design.md`：协议，包括事先写好的结果分支。
- `docs/research/decisions/toy-standardization.md`：设计确认、跳过文献检索和执行授权的原话。
- `experiment_logs/<日期>_toy_standardization/manifest.json`：运行身份。
- `experiment_logs/<日期>_toy_standardization/report.md`、`reproducibility.md`：报告和复现记录。
- `docs/research/CLAIMS.md`、`ARCHIVE.md`：主张和归档。

想自己试一下校验，可以在示例项目里改动一处再运行 `python3 scripts/ops/check_research_docs.py`，例如删掉归档里的 `reproducibility_level`，或者改一下 `design.md`。

## 本目录的内容

- `run_example.py`：上面的全过程。
- `project/src/toy_experiment.py`：运行脚本。实验部分只用标准库，通过 `scripts/ops/research_run_support.py` 报告检查点。
- `project/src/recompute.py`：独立重算，不导入运行脚本。
- `protocol/`：示例的登记内容（proposal、design、tasks、spec），其中 `{{DATE}}` 在运行时换成当天日期。
