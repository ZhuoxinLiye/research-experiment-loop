# ADR Format

<!-- Adapted from https://github.com/mattpocock/skills, tuned for a CS/ML research repo. -->

ADRs live in `docs/adr/` (created lazily) with sequential numbering: `0001-slug.md`, `0002-slug.md`, etc.

## Template

```md
# {Short title of the decision}

{1-3 sentences: what's the context, what did we decide, and why.}
```

An ADR can be a single paragraph: the value is recording *that* a decision was made and *why*.

## Optional sections

Only include these when they add genuine value. Most ADRs won't need them.

- **Status** frontmatter (`proposed | accepted | deprecated | superseded by ADR-NNNN`) — useful when decisions are revisited
- **Considered Options** — only when the rejected alternatives are worth remembering
- **Consequences** — only when non-obvious downstream effects need to be called out
- **Evidence** — for research decisions: the experiment/report that justified it, cited by path (`docs/...`) with the key number. A decision whose evidence can't be found gets re-litigated.

## Numbering

Scan `docs/adr/` for the highest existing number and increment by one.

## When to offer an ADR

Only when the three criteria in [SKILL.md](./SKILL.md#offer-adrs-sparingly) all hold.

### Research categories that get re-litigated without a record

- **Evaluation-protocol decisions.** How padding is handled, seed policy, which split, CI clustering unit (per-question vs per-image), multiple-comparison policy. These silently change every downstream number.
- **Hyperparameter freezes.** "temperature = 0.7, frozen after the pilot sweep" — with the evidence path. Prevents endless re-tuning and post-hoc cherry-picking.
- **Killed directions / negative results.** "Query expansion is dead: 7 losses, 1 tie, 0 wins across the model × dataset matrix" — the explicit no-s stop a dead idea from being quietly revived three months later. This is the single highest-value ADR category in a research repo.
- **Claim-scoping decisions.** What the paper deliberately does NOT claim (e.g. "we make no per-category claims; per-category cells don't survive Bonferroni"). Protects against scope creep during writing and rebuttal.
- **Rejected alternatives when the rejection is non-obvious.** If you considered a fusion/ensemble and killed it because the headroom was resampling noise, record it — otherwise someone will propose it again.
