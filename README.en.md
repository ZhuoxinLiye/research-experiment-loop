# Research Experiment Loop

[中文](README.md)

A research-experiment workflow for AI coding agents: a set of skills, plus scripts that check whether the skills were followed. Written for computer-science researchers who run experiments and read papers with an agent. It has been used with Claude Code and Codex; the rules live in `AGENTS.md` and the skill files, the checks are Python scripts and Git, and nothing depends on a feature of one particular agent.

It governs process, not content. You decide the research question, the trade-offs and the conclusions; the agent checks facts, keeps the records and runs what you approved.

## What it prevents

| What tends to happen without a process | What this workflow does | What enforces it |
| --- | --- | --- |
| You said "design it, don't run it"; a later session ran it | Design confirmation, protocol freeze and permission to run are recorded separately, each pointing at your saved words | The checker rejects it; the run helper refuses to create the run |
| A threshold, metric or control changed after the results came in | Freezing stores a digest of the protocol; any later edit no longer matches | The checker |
| Nobody can say which code, configuration and data produced a number | Every run has an identity record and a snapshot of its source files | Written by the run helper, fields checked by the checker |
| "The script exited normally" is treated as "the claim holds" | Results are first recomputed independently; reproduction has four levels; invalid results are kept apart from negative ones | The checker requires the report and the level; the recomputation itself is your script |
| A new session takes an old plan for the current one, or cannot find where things stood | Every kind of fact has one home; one command at session start prints the current focus and next step; finished entries move to an archive | The checker, and an optional pre-commit guard |
| The same status is written on several pages; one is updated, another forgotten | One command per event: plans and runs each have one home, and the fields that repeat them on other pages are derived by a script; every command checks the documents and undoes itself if the check fails | The state commands, the checker |
| An experiment finishes overnight; nobody updates the state or runs the check | Runs are started by a supervising command that records how the process ended and re-checks the documents; the next session starts with a list of what was left undone | The run helper; the list at session start; the optional pre-commit guard |
| State pages keep growing until the current facts are buried under old entries | One command moves finished plans to the archive, another moves old prose to a dated snapshot; a page over its length budget is reported | Reported by the checker (not an error); what the prose says is a skill rule |
| A change of direction rests only on your own results, or on a sudden idea | The literature is searched as soon as a direction comes up, and only a preliminary view is given until it returns; changing the direction page or freezing a design requires stating what literature it rests on; the survey answers five questions from at least three papers read beyond the abstract, with every quote verified | The survey checker and the quote checker, the state commands, the checker; whether the search starts during a discussion is a rule in `AGENTS.md`, which every agent reads, since no script sees the conversation |
| The agent asks a string of questions in internal jargon | Questioning rules: terms are explained first, every question comes with a recommended answer and its consequence | Skill text only, no script |
| To look rigorous, the agent turns every conceivable factor into an ablation and hedges every number and conclusion; exploration branches endlessly and slows down | One main comparison per design; confounds are triaged and only those that could flip the verdict get a control, at most one extra control by default; numbers are reported directly, interval statistics only on request; the next step favours a bolder hypothesis | Registration template prompts; otherwise skill text |

The last column is candid: where a script exists, breaking the rule is an error; where it says "skill text", it depends on the agent following the skill. The full mapping is in [design principles](docs/design-principles.md) (Chinese).

## Quick start

Requires Python 3.10+, PyYAML and Git.

```bash
git clone https://github.com/ZhuoxinLiye/research-experiment-loop.git
python3 research-experiment-loop/install.py --target /path/to/your/project
```

Installation copies skills and scripts only and records what it installed in `.research-loop/installed.json` (commit that file with them: upgrades use it to tell which files you edited). It writes no research document and changes no Git setting. Then open your agent in the project and say:

> Initialize the research workflow

Following the `research-init` skill, the agent first detects what the repository and the machine already have, then asks the five things only you can decide (new project or adopting existing results, how experiments are registered, who may authorize a run, what counts as independent review, whether a change of direction requires a literature check), each with a recommended answer. "Accept all recommendations" is a valid reply. The answers and your own words go into `docs/research/PROFILE.md`, which every skill reads from then on.

Without an agent:

```bash
cd /path/to/your/project
python3 scripts/ops/research_init.py detect          # read-only: what was found, what is recommended
python3 scripts/ops/research_init.py apply --defaults --set language=en
python3 scripts/ops/research_init.py selfcheck       # proves this installation rejects three kinds of violation
```

## A complete example first

```bash
python3 examples/toy-standardization/run_example.py
```

It creates a project in a temporary directory and takes a small experiment (a few seconds, CPU only) through the whole loop: install, initialize, register, be refused when starting too early, freeze, authorize, run, recompute independently, report, archive. The example's documents are in Chinese; see [the example](examples/toy-standardization/README.md).

## One round of an experiment

| Step | Skill | What it leaves | What blocks it |
| --- | --- | --- | --- |
| Turn a question into a falsifiable design | `research-experiment-plan`, `research-grill` | Design draft, the user's decisions in their words | An open trade-off |
| Check the literature on a change of direction | `research-literature-claims` | Claim cards, a synthesis | A quote that is not in the full text |
| Register and freeze the protocol | `research-experiment-register` | `openspec/changes/<id>/`, the protocol digest | Unfilled template slots; an unconfirmed design |
| Run | `research-experiment-run` | Run identity, source snapshot, checkpoints | No permission to run; a protocol edited after the freeze |
| Review | `research-experiment-review` | Independent recomputation record, run report | Falling short of the project's minimum reproduction level |
| Reconcile | `research-experiment-reconcile` | Updated current state, claims, archive | Documents that contradict each other |
| Change session or machine | `handoff` | A handoff packet | — |

`research-experiment-loop` is the entry point: it picks one of these for what you want to do now.

## Works with any agent

Whatever has to happen "automatically" hangs on three places every agent passes through, not on one client's hook feature:

| Trigger | What happens | Command |
| --- | --- | --- |
| The experiment process itself | Its process is recorded before it starts; when it ends, the result is recorded, the documents are re-checked and the log index is updated, with or without an agent attached | `research_run_support.py exec --run <run directory>` |
| The scripts every agent calls | A state command checks the documents after writing and undoes itself on failure; the session start lists what was left undone; the end of a turn checks again | `research_state.py …`, `research_context.py`, `research_context.py --pending` |
| A Git commit | A commit that touches research state is checked and stopped if the documents fail (optional, switched on at initialization) | `scripts/hooks/git/pre-commit` |

All an agent has to do is follow `AGENTS.md`: run one command at the start and one at the end of a session, and change state with commands instead of editing by hand. `research_context.py --pending` exits with status 1 when something remains, so it can be wired into a scheduler, CI, or any client's own hooks.

## What gets installed

- Skills in `.agents/skills/`, linked into `.claude/skills/`:
  - workflow: `research-init`, `research-experiment-loop`, `-plan`, `-register`, `-run`, `-review`, `-reconcile`, `handoff`, `research-cloud-writeback`
  - discussion and records: `research-grill`, `grilling`, `grill-with-docs`, `domain-modeling`
  - literature: `research-literature-claims`, `research-close-reading`
- Scripts:
  - `scripts/ops/research_context.py`: project profile, current focus and next step at session start, followed by what was left undone; `--pending` prints only the latter
  - `scripts/ops/research_state.py`: the commands that change state (index, freeze, authorize, complete, archive, refocus, declare what the direction rests on, and so on); they keep the pages in step and check them
  - `scripts/ops/check_research_docs.py`: checks state documents, registrations, run records and the archive
  - `scripts/ops/research_init.py`: detect, write the profile, self-check
  - `scripts/ops/research_register.py`: registration, check and protocol digest without OpenSpec
  - `scripts/ops/research_run_support.py`: run identity, supervised start (`exec`), checkpoints, drift detection
  - `scripts/literature/fetch_paper.py`, `check_quotes.py`: fetch a paper's full text with paragraph anchors; verify quotes
  - `scripts/literature/check_synthesis.py`: checks a literature survey written for a change of direction
  - three things that are off by default: the experiment log index (`scripts/hooks/`), the pre-commit guard (`scripts/ops/check_research_commit.py`) and GitBook navigation (`scripts/gitbook/`)

Initialization adds seven documents under `docs/research/` (profile, current state, direction, plan index, run index, claims, archive), a literature index, and a managed block in `AGENTS.md`. If there is no `CLAUDE.md` it creates one that only imports `AGENTS.md`, and it adds three lines to `.gitignore` (the full-text cache, log entries that could not be written, `__pycache__`). Existing files are never overwritten.

## Optional dependencies

| For | Needs | Without it |
| --- | --- | --- |
| Registering with OpenSpec | the [OpenSpec](https://github.com/Fission-AI/OpenSpec) CLI | Plain registration: same directory layout, built-in check; switch later without migrating anything |
| Reading papers | Python packages `beautifulsoup4` and `lxml`; `pdftotext` (poppler-utils) | The literature skills cannot fetch full text |
| Publishing documents | GitBook | No navigation is generated |

The switches live in `docs/research/PROFILE.md`; see the [profile reference](docs/profile.md) (Chinese).

## What is verified and what is not

- Automated tests cover the scripts: the validation rules, initialization, plain registration, the state commands (including restoring files after a failed write, and parallel checkpoints), run identity and the supervised start, the list at session start, the commit guard, the log index, the literature tools and the survey check (offline), installation and upgrade, the eval scoring, and the end-to-end example above. A further group checks the release itself: links and script paths in the documents exist, the rule table in the design principles matches the code, and no personal path is in the repository. Run `python3 -m pytest tests`.
- Not verified automatically: whether an agent actually follows the skills, including whether it searches the literature first when a direction is discussed and whether it presents a preliminary view as a conclusion. `evals/` holds scenarios and scoring scripts that you run with your own agent; see [evals/README.md](evals/README.md). No agent results ship with this repository.
- What no script can check: whether a literature search was thorough and the reading careful; whether "this is not a change of direction" is true (the scripts only verify that the direction being continued has a literature basis and that the research question is unchanged); whether a freeze written by hand, around the command, ever answered the literature gate.
- Not covered by the automated tests: downloading in `fetch_paper.py` (no test touches the network; one arXiv paper was fetched and its quotes checked by hand before release) and the shell wrapper of the log watcher.
- The tests have only been run on Linux with Python 3.12. The scripts are written to Python 3.10 syntax and standard library, but have not been run on 3.10, 3.11, macOS or Windows. The supervised start and the lock around concurrent writes use POSIX process and file-lock interfaces; there is a fallback for Windows that has not been tried.
- The literature tools parse arXiv's HTML version best; PDF-only papers get coarser anchors (page and text block).

## Language

The skill text is Chinese. With `language: en` in the profile, the generated state documents, registration templates, the `AGENTS.md` block and script output are English; the skill text has no English edition yet.

## More

- [Design principles](docs/design-principles.md): what each rule prevents and what checks it (Chinese)
- [Profile reference](docs/profile.md) (Chinese)
- [Upgrading](docs/upgrading.md): from 0.1, and later upgrades (Chinese)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

## License and credits

MIT. The skills `grilling`, `grill-with-docs` and `domain-modeling` are adapted from Matt Pocock's [skills](https://github.com/mattpocock/skills). Registrations use the OpenSpec change-directory layout; OpenSpec's tools and documentation are not redistributed here. See [NOTICE](NOTICE).
