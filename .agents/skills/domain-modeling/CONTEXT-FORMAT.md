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
- **Only include terms specific to this project.** General programming or statistics concepts (p-value, CI) don't belong; a project *policy* built on them ("our clustering unit is the image") and internal codenames for methods, ablation arms and pipeline stages do.
- **Pin the codename ↔ paper-name mapping.** When a method has a different name in the tex, the entry states both.
- **Group terms under subheadings** when natural clusters emerge (e.g. Methods & ablation arms / Pipeline stages / Evaluation & statistics).

## Single vs multi-context repos

**Single context (most repos):** One `CONTEXT.md` at the repo root.

**Multiple contexts:** A root `CONTEXT-MAP.md` lists the contexts, where they live and how they relate, usually method code / eval harness / paper tex:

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

With multiple contexts, infer which one the current topic relates to; if unclear, ask.
