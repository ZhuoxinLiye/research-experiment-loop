---
name: domain-modeling
description: Build and sharpen a project's domain model. Use when discussing codebase or paper terminology, writing or editing a CONTEXT.md, or recording or editing an ADR / research decision record.
---

<!-- Adapted from https://github.com/mattpocock/skills (skills/engineering/domain-modeling), tuned for a CS/ML research repo. -->

# Domain Modeling

Actively build and sharpen the project's domain model as you design. This is the *active* discipline — challenging terms, inventing edge-case scenarios, and writing the glossary and decisions down the moment they crystallise. (Merely *reading* `CONTEXT.md` for vocabulary is not this skill — that's a one-line habit any skill can do. This skill is for when you're changing the model, not just consuming it.)

## File structure

Most repos have a single context:

```
/
├── CONTEXT.md
├── docs/
│   └── adr/
│       ├── 0001-paired-seed-eval-protocol.md
│       └── 0002-temperature-frozen-at-0.7.md
└── src/
```

If a `CONTEXT-MAP.md` exists at the root, the repo has multiple contexts. The map points to where each one lives (e.g. method code vs paper tex vs eval harness as separate contexts).

Create files lazily — only when you have something to write. If no `CONTEXT.md` exists, create one when the first term is resolved. If no `docs/adr/` exists, create it when the first ADR is needed.

## During the session

### Challenge against the glossary

When the user uses a term that conflicts with the existing language in `CONTEXT.md`, call it out immediately. "Your glossary defines 'hard negative' as a retrieved passage that shares the query's entities but not its answer, but here you seem to mean any low-ranked passage — which is it?"

### Sharpen fuzzy language

When the user uses vague or overloaded terms, propose a precise canonical term. Research repos accumulate codenames fast (method variants, ablation arms, internal shorthands like `rr2`, `pilot0`, `bm25+rr`); every one of them needs exactly one definition, or drafts, scripts, and results tables silently diverge.

### Discuss concrete scenarios

When domain relationships are being discussed, stress-test them with specific scenarios. Invent scenarios that probe edge cases and force the user to be precise about the boundaries between concepts.

### Cross-reference with code AND results

When the user states how something works, check whether the code agrees. When the user states what an experiment showed, check whether the results files agree — re-read the actual table/log and cite the path and number. If you find a contradiction, surface it: "You said the attraction term helps, but the bake-off table at docs/... shows it losing in 10/11 rows — which is right?"

### Update CONTEXT.md inline

When a term is resolved, update `CONTEXT.md` right there. Don't batch these up — capture them as they happen. Use the format in [CONTEXT-FORMAT.md](./CONTEXT-FORMAT.md).

`CONTEXT.md` should be totally devoid of implementation details. Do not treat `CONTEXT.md` as a spec, a scratch pad, or a repository for implementation decisions. It is a glossary and nothing else.

### Offer ADRs sparingly

Only offer to create an ADR when all three are true:

1. **Hard to reverse** — the cost of changing your mind later is meaningful (re-running a sweep, re-writing a section, un-claiming a result)
2. **Surprising without context** — a future reader will wonder "why did they do it this way?"
3. **The result of a real trade-off** — there were genuine alternatives and you picked one for specific reasons

If any of the three is missing, skip the ADR. Use the format in [ADR-FORMAT.md](./ADR-FORMAT.md), which includes research-specific categories: protocol decisions, hyperparameter freezes, killed directions, and claim-scoping decisions.
