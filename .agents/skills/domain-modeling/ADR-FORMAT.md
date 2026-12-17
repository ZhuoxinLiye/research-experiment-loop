# ADR Format

<!-- Adapted from https://github.com/mattpocock/skills, tuned for a CS/ML research repo. -->

ADRs live in `docs/adr/` and use sequential numbering: `0001-slug.md`, `0002-slug.md`, etc.

Create the `docs/adr/` directory lazily — only when the first ADR is needed.

## Template

```md
# {Short title of the decision}

{1-3 sentences: what's the context, what did we decide, and why.}
```

That's it. An ADR can be a single paragraph. The value is in recording *that* a decision was made and *why* — not in filling out sections.

## Optional sections

Only include these when they add genuine value. Most ADRs won't need them.

- **Status** frontmatter (`proposed | accepted | deprecated | superseded by ADR-NNNN`) — useful when decisions are revisited
- **Considered Options** — only when the rejected alternatives are worth remembering
- **Consequences** — only when non-obvious downstream effects need to be called out
- **Evidence** — for research decisions: the experiment/report that justified it, cited by path (`docs/...`) with the key number. A decision whose evidence can't be found gets re-litigated.

## Numbering

Scan `docs/adr/` for the highest existing number and increment by one.

## When to offer an ADR

All three of these must be true:

1. **Hard to reverse** — the cost of changing your mind later is meaningful
2. **Surprising without context** — a future reader will look at the code (or the paper) and wonder "why on earth did they do it this way?"
3. **The result of a real trade-off** — there were genuine alternatives and you picked one for specific reasons

If a decision is easy to reverse, skip it — you'll just reverse it. If it's not surprising, nobody will wonder why. If there was no real alternative, there's nothing to record beyond "we did the obvious thing."

### What qualifies — engineering

- **Architectural shape.** "Rerankers are pluggable behind a single interface." "Retrieval and reranking are decoupled."
- **Technology choices that carry lock-in.** Backbone model, eval harness, benchmark suite versions. Not every library — just the ones that would take weeks to swap out.
- **Deliberate deviations from the obvious path.** Anything where a reasonable reader would assume the opposite. These stop the next person from "fixing" something that was deliberate.
- **Constraints not visible in the code.** "Evals must run on a single 24GB GPU." "The camera-ready is frozen; its tex directory is archive-only."

### What qualifies — research (the categories that get re-litigated without a record)

- **Evaluation-protocol decisions.** How padding is handled, seed policy, which split, CI clustering unit (per-question vs per-image), multiple-comparison policy. These silently change every downstream number.
- **Hyperparameter freezes.** "temperature = 0.7, frozen after the pilot sweep" — with the evidence path. Prevents endless re-tuning and post-hoc cherry-picking.
- **Killed directions / negative results.** "Query expansion is dead: 7 losses, 1 tie, 0 wins across the model × dataset matrix" — the explicit no-s stop a dead idea from being quietly revived three months later. This is the single highest-value ADR category in a research repo.
- **Claim-scoping decisions.** What the paper deliberately does NOT claim (e.g. "we make no per-category claims; per-category cells don't survive Bonferroni"). Protects against scope creep during writing and rebuttal.
- **Rejected alternatives when the rejection is non-obvious.** If you considered a fusion/ensemble and killed it because the headroom was resampling noise, record it — otherwise someone will propose it again.
