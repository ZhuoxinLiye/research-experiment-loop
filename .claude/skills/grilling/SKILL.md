---
name: grilling
description: Grill the user relentlessly about a plan, decision, experiment design, or paper claim. Use when the user wants to stress-test their thinking, or uses any 'grill' trigger phrases.
---

<!-- Adapted from https://github.com/mattpocock/skills (skills/productivity/grilling), tuned for a CS/ML research repo. -->

Interview the user relentlessly until you reach a shared understanding. Map this as a **design tree**: every decision branches into the decisions that hang off it.

Work the tree in **rounds**. The **frontier** is every decision whose prerequisites are already settled — the questions you can ask _now_ without guessing at answers you haven't heard yet. Ask the whole frontier in one round: number each question and give your recommended answer. Then wait for the user's answers before the next round.

Each question should be formatted like so:

```
❓ **Q1** - **<question title>**: <question body, might be multiple paragraphs, including multiple choices>

➡️ <your recommended answer>
```

Ask user-facing questions in the language the user is working in.

## Plain-language rule for research users

研究审问面向用户时，优先使用中文解释，不把内部流程词或英文缩写直接当作问题。每轮开头先用不超过三句话说明“前面已经确定了什么、本轮只要决定什么、这个决定会影响哪一步”。问题数量根据当前设计树的独立前置决定安排，不设固定上限。

- 第一处出现的术语必须先写中文含义，再在括号中保留英文或代码名。例如“候选范围（candidate pool）”、“按图片分组的重复抽样（cluster bootstrap）”。之后才可以使用简称。
- `RCD`、`Gate B`、`D1`–`D4`、`LLM`、`CLIP`、`OCR` 等项目名或缩写必须随上下文解释；如果不是本轮必须区分的对象，就不用缩写。
- 把 `primary family` 说成“主要比较组”，把 `pool-hit` 说成“正确证据已经进入候选范围”，把 `reference cardinality` 说成“参考 token 的数量”，把 `feature-space` 说成“用于比较 token 的特征表示”。
- 不向用户输出 `frontier`、`design tree`、`cheapest kill` 这类流程黑话；分别改说“当前可以决定的问题”“问题之间的先后关系”“最便宜的先做检查”。
- 问题按前置关系和用户负担安排；一个问题只解决一个取舍。相互独立的问题可以放在同一轮，依赖尚未确定的问题必须留到后续轮次，不用一次列完内部设计树。
- 每个问题都要说明：它在当前脉络中的作用、可选答案、推荐答案以及选择后的下一步。不要只给术语和阈值，让用户猜它们为什么重要。
- 用户表示听不懂或要求通俗解释时，先暂停新增问题，回顾已确定的背景并把尚未决定的内容全部翻译成白话；不要只替换少数词语后继续推进。

Each round the user answers reshapes the tree — settled decisions push the frontier outward and unblock questions that depended on them. Recompute the frontier and ask the next round. A question whose answer depends on another question still open in this round belongs to a _later_ round, not this one.

Finding _facts_ is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, etc.), dispatch a sub-agent to find it — don't ask the user for anything you could look up yourself. Don't block on it: a running exploration is an unsettled prerequisite, so only the questions downstream of it wait for the sub-agent to report — ask the rest of the frontier now. The _decisions_ are the user's — put each to them and wait.

## Research plans: mandatory branches

When the thing under the grill is a research plan — an experiment design, a paper claim, a rebuttal strategy, a new direction — the design tree MUST grow these branches. Visit each one explicitly; never leave it silently assumed:

1. **Claim & falsifiability** — What exactly is being claimed, and what concrete result would kill it? Pre-register the decision rule (which number, which threshold, which branch to take) _before_ running anything. A result that fits no pre-registered branch means the design is broken, not that the numbers need reinterpreting.
2. **Controls & baselines** — What is the positive control (a manipulation that MUST move the metric — if it doesn't, the benchmark can't see effects of this size)? Is the comparison fair (same pool, same budget, same seeds, same prompt)? What does `random` score?
3. **Statistical validity** — Paired or unpaired test? Multiple-comparison correction across cells? What is the clustering unit for CIs (per-question vs per-image)? Is the expected effect above the minimum detectable effect, or is this experiment underpowered before it starts?
4. **Confounds** — What _else_ could produce the same number? (This repo's history: padding tokens, plumbing bugs producing identical answer files, proxy metrics that don't measure the construct.) Name at least one candidate confound and how the design excludes it.
5. **Novelty / scoop risk** — Has this been done? A literature check is a _fact_, not a decision: dispatch it, don't ask the user to remember.
6. **Cost & the cheapest kill** — GPU-hours for the full plan, and the cheapest slice that could falsify the idea first. Run the kill-shot before the full sweep.

## Facts in a research repo

Facts here include more than the filesystem:

- **Numbers**: never trust a remembered score — re-read the results table, eval log, or answers file and cite the path.
- **Protocol as-implemented**: what the eval script actually does can differ from what the user believes it does (silently dropped arguments have happened here). Read the script.
- **Literature**: prior-work and scoop checks are lookups, not user questions.

The session is done when the frontier is empty: every branch of the design tree visited, nothing left silently assumed. Do not act on it until the user confirms you have reached a shared understanding.
