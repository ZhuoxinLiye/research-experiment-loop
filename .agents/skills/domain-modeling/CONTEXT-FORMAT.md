# CONTEXT.md Format

<!-- Adapted from https://github.com/mattpocock/skills, tuned for a CS/ML research repo. -->

## Structure

```md
# {Context Name}

{One or two sentence description of what this context is and why it exists.}

## Language

**Hard negative**:
A retrieved passage that shares the query's named entities but does not contain the answer.
_Avoid_: distractor, confusing passage, bad hit

**Candidate pool**:
The passages that survive first-stage retrieval, from which the reranker selects the final K.
_Avoid_: subset, candidates, stage-1 output

**Positive control**:
A manipulation known to move the metric, run to verify the benchmark can detect effects of the size under study.
_Avoid_: sanity check, upper bound
```

## Rules

- **Be opinionated.** When multiple words exist for the same concept, pick the best one and list the others under `_Avoid_`.
- **Keep definitions tight.** One or two sentences max. Define what it IS, not what it does.
- **Only include terms specific to this project's context.** General programming concepts don't belong. General *statistics* concepts (p-value, CI) don't belong either — but a project-specific *policy* built on them ("our clustering unit is the image") is a term worth pinning, and internal codenames for methods, ablation arms, and pipeline stages absolutely belong: they are exactly the words that drift between the code, the scripts, the results tables, and the paper.
- **Pin the codename ↔ paper-name mapping.** When a method has an internal codename and a different name in the tex, the glossary entry must state both, or the paper and the results tables become un-joinable.
- **Group terms under subheadings** when natural clusters emerge (e.g. Methods & ablation arms / Pipeline stages / Evaluation & statistics).

## Single vs multi-context repos

**Single context (most repos):** One `CONTEXT.md` at the repo root.

**Multiple contexts:** A `CONTEXT-MAP.md` at the repo root lists the contexts, where they live, and how they relate to each other. In a research repo the natural split is usually method code / eval harness / paper tex:

```md
# Context Map

## Contexts

- [Method](./method/CONTEXT.md) — method components and stages
- [Evaluation](./evaluation/CONTEXT.md) — benchmarks, protocols, statistics policies
- [Paper](./paper/CONTEXT.md) — names and claims as published

## Relationships

- **Method → Paper**: internal codenames map to paper names (list the mapping)
- **Evaluation → Method**: protocol decisions (padding, seeds, clustering unit) constrain what method claims are testable
```

The skill infers which structure applies:

- If `CONTEXT-MAP.md` exists, read it to find contexts
- If only a root `CONTEXT.md` exists, single context
- If neither exists, create a root `CONTEXT.md` lazily when the first term is resolved

When multiple contexts exist, infer which one the current topic relates to. If unclear, ask.
