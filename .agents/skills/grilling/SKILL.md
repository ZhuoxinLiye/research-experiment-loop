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

面向用户的表达规则（词的三类处理、不让用户回忆、每轮的结构、用户听不懂时的处理）以 `research-grill` 技能"面向用户的表达"一节为唯一主本，本技能不再复制；项目术语的统一写法见仓库根目录 `CONTEXT.md`。本技能只补充上方的 ❓/➡️ 问题格式与下方的轮次组织。

Each round the user answers reshapes the tree — settled decisions push the frontier outward and unblock questions that depended on them. Recompute the frontier and ask the next round. A question whose answer depends on another question still open in this round belongs to a _later_ round, not this one.

Finding _facts_ is your job, never the user's. When a frontier question needs a fact from the environment (filesystem, tools, etc.), dispatch a sub-agent to find it — don't ask the user for anything you could look up yourself. Don't block on it: a running exploration is an unsettled prerequisite, so only the questions downstream of it wait for the sub-agent to report — ask the rest of the frontier now. The _decisions_ are the user's — put each to them and wait.

## Research plans: mandatory branches

When the thing under the grill is a research plan — an experiment design, a paper claim, a rebuttal strategy, a new direction — the design tree MUST grow these branches. Visit each one explicitly; never leave it silently assumed:

1. **Claim & falsifiability** — What exactly is being claimed, and what concrete result would kill it? Pre-register the decision rule (which number, which threshold, which branch to take) _before_ running anything. A result that fits no pre-registered branch means the design is broken, not that the numbers need reinterpreting.
2. **Controls & baselines** — What is the positive control (a manipulation that MUST move the metric — if it doesn't, the benchmark can't see effects of this size)? Is the comparison fair (same pool, same budget, same seeds, same prompt)? What does `random` score?
3. **Statistical validity** — Paired or unpaired test? Multiple-comparison correction across cells? What is the clustering unit for CIs (per-question vs per-image)? Is the expected effect above the minimum detectable effect, or is this experiment underpowered before it starts?
4. **Confounds** — What _else_ could produce the same number? (Recurring examples: padding tokens counted as content, plumbing bugs producing identical answer files, proxy metrics that don't measure the construct.) Name at least one candidate confound and how the design excludes it.
5. **Novelty / scoop risk** — Has this been done? A literature check is a _fact_, not a decision: dispatch it, don't ask the user to remember. Run it under `research-literature-claims` rules (full text, anchored quotes checked by `check_quotes.py`, stated read scope; "not found" is not "does not exist").
6. **Cost & the cheapest kill** — GPU-hours for the full plan, and the cheapest slice that could falsify the idea first. Run the kill-shot before the full sweep.

## Facts in a research repo

Facts here include more than the filesystem:

- **Numbers**: never trust a remembered score — re-read the results table, eval log, or answers file and cite the path.
- **Protocol as-implemented**: what the eval script actually does can differ from what the user believes it does (a silently dropped argument is the classic case). Read the script.
- **Literature**: prior-work and scoop checks are lookups, not user questions.

The session is done when the frontier is empty: every branch of the design tree visited, nothing left silently assumed. Do not act on it until the user confirms you have reached a shared understanding.
