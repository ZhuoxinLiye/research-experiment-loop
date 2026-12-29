# Research handoff packet template

将此模板复制为 `docs/handoffs/<stable-slug>.md`，然后按实际任务填写。保留
未完成项，不用占位符掩盖未知状态。

```markdown
# Research handoff: <task title>

- handoff_id: `<stable-slug>`
- status: `active`  # active | paused | blocked | completed | superseded
- updated_at_utc: `YYYY-MM-DDTHH:MM:SSZ`
- current_agent: `<client/agent>`
- repository: `<repo path or URL>`
- branch: `<branch>`
- last_verified_commit: `<sha>`

## Decision target

本轮要决定什么，以及结果会如何改变研究路线。

## Research question and scope

- question:
- hypothesis / candidate explanations:
- in scope:
- out of scope:

## Current judgment

- observed:
- inferred:
- decision status: `open | proposed | accepted | bounded | refuted | blocked | closed`
- confidence and applicability boundary:

## Frozen protocol

- model / checkpoint:
- dataset / split / sample filter:
- method arms and baselines:
- budget / keep ratio:
- layer / feature space / scorer:
- seed / repetitions / clustering unit:
- primary metrics and comparison rule (interval method, if any):
- stop or decision rules:

## Evidence ledger

| Type | Finding or question | Exact path | Verification state |
| --- | --- | --- | --- |
| observed |  |  | verified / pending |
| inferred |  |  | supported / tentative |

## Execution state

- completed:
- in progress:
- running jobs: PID, host/GPU, command, cwd, log, output, last progress
- resumable command or script:
- latest artifact and integrity check:

## Open issues and conflicts

- unresolved:
- stale or superseded records:
- worktree changes that must be preserved:

## Next action

1. <one smallest action that can be verified>
2. <expected artifact or decision update>

## Resume prompt

Continue `<stable-slug>` from this packet. Read this file first, then verify the
listed commit, current research state, linked protocol/findings, running jobs and
artifacts. Preserve frozen semantics and decision rules. Start with `Next action`,
record observed/inferred/planned separately, and update this packet after the action.
```

