# Changelog

## Unreleased

Experiment design and result writing are less defensive (design principle 17).

Changed

- Confounds are triaged: only one that alone could produce or erase an effect of the expected size gets a control; beyond the main comparison at most one extra control condition by default, more only with the user's agreement; the rest are listed in one line as "known, not controlled" and spawn no ablation (`grilling`, `research-grill`, `research-experiment-plan`, registration templates).
- Interval statistics (confidence intervals, bootstrap, multiple-comparison correction, power analysis) are no longer required by default; numbers and differences are reported directly. The review audit, R3 definition, scenario matrix and handoff template check intervals only when the protocol uses them.
- The registration template no longer requires both a positive and a negative control.
- Result brief: the "overclaims that must not go into the paper" item is removed; the next step favours a bolder hypothesis or extension, and a new direction action `extend` is added.
- The literature gate applies only where a direction is written down: before `DIRECTION.md` changes or a direction-changing design is frozen. Discussion is free; there is no forced search or fixed "not yet checked against the literature" disclaimer while talking. The scripts are unchanged.
- `grilling` has three mandatory branches (claim & falsifiability, confounds, cheapest kill); baselines, comparison and novelty are visited only when they could change the design.
- `research-close-reading`: each unit defaults to four items; "guess before reading" runs only when the user asks.
- The skill text is about a third shorter: repeated rules now link to one owner, and field lists that scripts write (manifest identity, protocol digest, profile fields) point to the script or `docs/profile.md`. Conceptual plan states that no script uses (`idea`, `context_audit`, `next_cycle` and others) are removed from the state machine. Duplicate rows in the scenario matrix are merged. The managed `AGENTS.md` block is shorter.

Removed

- `references/history-audit.md` (a blank template for project-specific events; such decisions go in ADRs).

Fixed

- Handoff packets are named `docs/handoffs/<experiment-id>.md`, the name `research_context.py` looks for; the skill used to suggest a free-form slug.
- `research-literature-claims` now describes `check_quotes.py` correctly: NOT FOUND, WRONG ANCHOR and UNKNOWN ANCHOR must be fixed; a quote with no anchor is only reported.

## 0.2.0 (2026-12-17)

The suite can now be installed into a project other than the one it grew in.

Added

- `install.py`: installs or upgrades the suite in a target project; never overwrites files it did not write or that were edited since. Untouched files of a hand-copied 0.1 are recognised and upgraded in place.
- `research-init` skill and `scripts/ops/research_init.py`: detect what the repository and machine have, ask only what the user must decide, record the answers with their source in `docs/research/PROFILE.md`, and self-check the guard rails in a throwaway copy.
- Project profile (`docs/research/PROFILE.md`): registration mode, navigation, language, minimum reproduction level, optional hooks, literature gate, authorization rule, budget, review rule.
- Plain registration (`scripts/ops/research_register.py`): the OpenSpec change layout without the OpenSpec CLI, with a built-in structural check. A filled plain registration passes `openspec validate --strict`.
- `scripts/ops/research_run_support.py`: run identity, source snapshot, checkpoints and drift detection; refuses to create a run for a plan that is not frozen and authorized.
- `scripts/ops/research_context.py` and `check_research_docs.py`: session context and the combined document check.
- Three optional components, off by default: the experiment log index (`scripts/hooks/`), which never renames, moves or deletes anything; the pre-commit guard (`scripts/ops/check_research_commit.py`); and the GitBook navigation generator (`scripts/gitbook/`), which leaves a `SUMMARY.md` it did not write alone unless `--adopt` is given.
- Literature skills `research-literature-claims` and `research-close-reading`, with `scripts/literature/fetch_paper.py` and `check_quotes.py`.
- The literature gate: a change of research direction requires a literature check before the first design of the new direction is frozen, unless the user decides to skip it.
- State commands (`scripts/ops/research_state.py`): one command per event of a plan (index, stage, freeze, authorize, amend, complete, close, archive, focus, next, block, rotate, direction, sync). Plans are owned by the plan index and runs by their manifests; the fields that repeat them at the top of the state pages are derived by the script. Every command re-checks the documents and restores every file if it introduced a problem.
- Supervised runs (`research_run_support.py exec`): the recorded command is started under supervision, its process is recorded before it starts, and when it ends its exit status is recorded, the documents are re-checked and the log index is updated, with no agent attached. Checkpoints keep the plan index and the front page in step.
- A list of what was left undone, recomputed at every session start (`research_context.py`, and `--pending` with exit status 1): failed checks, runs recorded as running whose process is gone, plans whose runs have all ended while the plan is still recorded as active, runs missing from the index, finished plans still in the live index, pages over their length budget.
- Keeping the state pages short: `archive` moves finished plans and their runs to the archive, `rotate` moves a page's prose to a dated snapshot under `docs/research/history/`, and the document check reports both conditions.
- The literature gate is checked where a direction is written down: `freeze` and the new `direction` command both ask whether the change was surveyed, skipped by the user's recorded decision, or is not a change of direction; the direction page carries a declaration that the document check compares with its content. `scripts/literature/check_synthesis.py` checks a survey: the search on record, five questions answered from claim cards read beyond the abstract (or "not found" with the scope searched), at least three papers read, quotes still verifiable.
- The block in `AGENTS.md` now carries the rules that must hold before any skill is opened: how a session starts and ends, that state is changed with commands, and that a direction raised in conversation is surveyed before conclusions are drawn.
- A worked example (`examples/toy-standardization`) that is also the end-to-end test.
- Scenario evals (`evals/`) for checking agent behaviour with your own agent.
- Tests for the scripts (not covered: downloading in `fetch_paper.py`, since no test touches the network, and the shell wrapper of the log watcher); documentation of the design principles, with a rule-to-check table that the tests keep in step with the code.
- English output for generated documents, templates and script messages (`language: en`). The skill text remains Chinese.

Changed

- All skills live in `.agents/skills`; `.claude/skills` holds relative links.
- The validator reads the project profile: plain or OpenSpec validation, GitBook navigation only when enabled, and a minimum reproduction level for completed plans (with a recorded exception path).
- `docs/research/ARCHIVE.md` is required.
- Project-specific paths, examples and links were removed from every skill; `history-audit.md` is now a template.
- Nothing that has to happen automatically depends on one agent's hooks: the triggers are the experiment process, the scripts every agent calls, and Git. The pre-commit guard can also run the document check (`check_research_commit.py --documents`, which the shipped hook passes).
- The skills name the command for each event instead of describing which fields to edit; the prose of a state page is replaced, not appended to.
- The first command that rewrites a state page writes its YAML block in one style: the same fields in the same order, but quoting may change, and comments in that block are not kept (the command says how many lines were dropped). The prose below the block is untouched. Fields that already hold the right value are left as written.

## 0.1.0 (2026-09-08)

First public version: the experiment loop skills (plan, register, run, review, reconcile), `research-grill`, `handoff`, the adapted `grilling`, `grill-with-docs` and `domain-modeling` skills, and `scripts/ops/validate_research_loop.py` with its tests.
