---
name: research-init
description: 首次安装、接管已有项目或修改项目配置时，用追问确定本项目怎样使用科研技能。
---

# Research Init

把这套技能装进一个具体项目：代理查事实，用户做取舍，结果写入文件。初始化之后，其他技能只读 `docs/research/PROFILE.md`，不再各自猜这个项目的做法。

## 何时使用

- 仓库没有 `docs/research/PROFILE.md`（`research_context.py` 提示尚未初始化）。
- 接管一个已有实验结果的项目。
- 用户要改登记方式、授权规则、复核要求、文献关或其他配置。
- 套件升级后，校验报告配置字段缺失或取值无效。

## 一、先查事实

运行 `python3 scripts/ops/research_init.py detect`。它只读，输出仓库已有的材料、可用工具、计算环境，以及每项设置的推荐值。这些事实不问用户。检测不到、但会改变推荐的事实（例如结果存放在仓库之外），先自己查，查不到再问。

## 二、只问需要用户决定的五件事

按 [grilling](../grilling/SKILL.md) 的格式一轮问完，表达遵循 [research-grill](../research-grill/SKILL.md)“面向用户的表达”。开头用两三句话说明：检测到了什么，这五项决定各影响哪一步，可以回答“全部按推荐”。每个问题给出推荐答案及其依据，依据来自检测结果。

1. **新项目，还是接管已有项目**（`mode`）。接管时列出检测到的已有结果和记录，并说明处理方式：原样保留，只建立入口；要把其中某项当证据引用时才做回溯登记，并标 retrospective。初始化时不批量补登记。
2. **实验怎样登记**（`registration`）。`openspec`：用 OpenSpec CLI 创建和校验，需要安装该工具。`plain`：用本套件的模板和内置检查，目录结构相同，以后可以直接换成 OpenSpec。检测到 CLI 时推荐前者，否则推荐后者。
3. **谁能授权执行，默认预算多少**（`execution_authorization`、`default_budget`、`compute`）。先说明这条规则的作用：登记和冻结都不等于可以运行，运行需要单独的授权。机器与他人共用时写明不得抢占或终止他人的任务。
4. **什么算独立复核**（`independent_review`、`minimum_reproducibility`）。说明四个复现等级各要做什么，见[执行与可复现性](../research-experiment-loop/references/execution-and-reproducibility.md)“复现等级”；推荐的最低要求是从原始产物独立重算主要指标。
5. **研究方向落档之前是否必须先查文献**（`literature_gate`）。规则见 research-grill“方向转变先过文献关”：讨论不受限，改方向页或冻结改方向的设计之前要有综述或跳过记录。关闭等于用户对本项目做了长期跳过的决定，此后的方向性设计一律标“文献未核查”。

以下设置不在第一轮问，先采用推荐值，第一次用到时再向用户确认并重跑初始化：导航发布（`navigation`）、实验日志钩子（`experiment_log_hook`）、提交前检查（`commit_guard`）。工作语言（`language`）取用户在本次对话中使用的语言。

用户说“全部按推荐”，或没有回答某一项时，该项采用推荐值，来源记为“默认值，未经用户确认”。不把未回答写成已同意。

## 三、写入

把答案写成一个 YAML 文件，放在会话临时目录。只写需要覆盖推荐值的设置；`decisions` 记录用户对每一项的原话和日期：

```yaml
mode: adopt
registration: plain
language: zh
default_budget: "每次授权不超过 2 个 GPU 小时"
decisions:
  registration: "用户 2026-01-05：先用轻量的"
  default_budget: "用户 2026-01-05：一次别超过两小时"
```

先运行 `python3 scripts/ops/research_init.py apply --answers <文件> --dry-run`，把将要创建和修改的文件告诉用户；用户确认后去掉 `--dry-run` 再运行。已有文件不会被覆盖；重复运行只更新项目配置和 `AGENTS.md` 中由本套件管理的那一段。

写入的内容：

- `docs/research/PROFILE.md`：项目配置和决定记录。
- 六份状态文档中尚不存在的：`CURRENT`、`DIRECTION`、`ACTIVE_PLAN`、`PROGRESS`、`CLAIMS`、`ARCHIVE`，格式见[文档契约](../research-experiment-loop/references/document-contracts.md)。
- `docs/literature/README.md`（文献索引）和 `.gitignore` 中的缓存条目。
- `AGENTS.md` 中的受管段落；没有 `CLAUDE.md` 时创建一份引用 `AGENTS.md` 的。

项目术语表 `CONTEXT.md` 不在此时创建，第一次确定术语时按 [domain-modeling](../domain-modeling/SKILL.md) 建立。

## 四、自检

运行 `python3 scripts/ops/research_init.py selfcheck`。它先校验文档，再在一份临时副本里验证本次安装会拒绝三件事：给只设计的计划加上执行授权，为未授权的计划登记运行，冻结之后修改协议。任何一项为 FAIL 都要先解决，不带着失败的自检开始实验。

然后向用户复述下面三个场景中本项目会怎么做，各用一两句话，依据是[场景表](../research-experiment-loop/references/scenario-matrix.md)和刚写入的配置：

- 用户说“开始设计，但先不要跑”；
- 新会话里用户说“接着上次的实验”；
- 用户说“换个方向试试”。

用户指出与预期不符的地方时，回到第二步改对应的设置。

## 接管已有项目

- 已有的结果、日志和笔记原样保留：不移动，不改名，不补写它们当时没有的协议。
- `PROFILE.md` 的“初始化时已有的材料”列出检测到的目录，`CURRENT.md` 的下一动作是盘点这些材料。
- 盘点时逐项分成三类，分类由用户决定：仍要作为证据引用的，做回溯登记并标 retrospective，复现等级按实际执行过的写；只作背景的，在 `DIRECTION.md` 中链接即可；已经无效或被取代的，记录原因，不删除。
- 历史运行缺少的身份字段写 `unknown`，不事后编造。
- 接管之后运行 `python3 scripts/ops/research_context.py --pending`，把遗留事项念给用户：没归档的已结束计划、过长的页面、没进索引的运行。它们可以分几次处理，先后由用户定。
- 原有的方向页没有“文献依据声明”。请用户决定现在的方向依据什么：已有的综述（补上“对本方向的检验”一节并通过 `scripts/literature/check_synthesis.py` 后，`research_state.py direction --literature <综述>`），或者明确决定不查（`--literature-skipped <保存了原话的文件>`）。声明之前，新计划不能声明“沿用原方向”。

## 修改配置

用户要改某项设置时只问那一项，把新值和用户原话写进答案文件后重新 `apply`。`PROFILE.md` 的决定记录追加一行，旧记录保留。改登记方式不影响已有登记：两种方式的目录结构相同。
