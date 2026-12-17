#!/usr/bin/env python3
"""Set a repository up for the research skills: detect facts, record decisions, check the guard rails.

  python3 scripts/ops/research_init.py detect
      Print what the repository and machine already have, with a recommended
      answer for every setting. Reads only; asks nothing.
  python3 scripts/ops/research_init.py apply --answers answers.yaml [--set key=value ...] [--dry-run]
  python3 scripts/ops/research_init.py apply --defaults
      Write docs/research/PROFILE.md, the state documents that do not exist yet,
      the literature index and the managed block in AGENTS.md. Existing files are
      never overwritten; re-running updates the profile and the managed block only.
  python3 scripts/ops/research_init.py selfcheck
      Run the document check, then prove in a throwaway copy that this
      installation rejects the three things the workflow exists to prevent.

The questions themselves are asked by the research-init skill; this script only
detects facts and writes files.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from research_profile import (BOOLEANS, CHOICES, NAVIGATION_MARKER, PROFILE_PATH, SUITE_VERSION, holds,  # noqa: E402
                              in_use, load_profile, profile_errors, read_frontmatter)
from validate_research_loop import SKILLS, WORKFLOW_FILES, direction_digests, protocol_digest, validate  # noqa: E402

BLOCK_START = "<!-- research-loop:start (managed by scripts/ops/research_init.py; change docs/research/PROFILE.md and re-run) -->"
BLOCK_END = "<!-- research-loop:end -->"
BLOCK = re.compile(r"<!-- research-loop:start.*?<!-- research-loop:end -->", re.S)
RESULT_DIRS = ("outputs", "output", "results", "runs", "logs", "checkpoints", "ckpt", "wandb", "mlruns",
               "lightning_logs", "experiments", "exp", "exps")
SETTINGS = ("mode", *CHOICES, *BOOLEANS, "python", "compute", "execution_authorization", "default_budget",
            "independent_review", "research_question")
TEXT_DEFAULTS = {
    "zh": {
        "execution_authorization": "每次运行前由用户在对话中明确授权；授权只对说明的实验和预算有效，不因切换会话或代理而失效或扩大",
        "default_budget": "未设定；每次授权时写明",
        "independent_review": "由没有参与该次运行的代理或会话，从原始产物独立重算主要指标",
        "research_question": "待定：第一次规划时由用户确定",
        "first_action": "用 research-experiment-plan 技能提出第一个研究问题",
        "adopt_action": "盘点已有结果（清单见 docs/research/PROFILE.md），决定哪些需要回溯登记",
        "unconfirmed": "默认值，未经用户确认",
        "unsourced": "已指定，未记录用户原话",
    },
    "en": {
        "execution_authorization": "The user authorizes each run explicitly in conversation; an authorization covers the stated experiment and budget only and neither lapses nor widens when the session or agent changes",
        "default_budget": "not set; state it with every authorization",
        "independent_review": "An agent or session that did not take part in the run recomputes the primary metrics from raw artifacts",
        "research_question": "To be decided by the user in the first planning session",
        "first_action": "Use the research-experiment-plan skill to state the first research question",
        "adopt_action": "Take stock of existing results (listed in docs/research/PROFILE.md) and decide which need retrospective registration",
        "unconfirmed": "default, not confirmed by the user",
        "unsourced": "set explicitly; the user's words were not recorded",
    },
}


def run(command: list[str], cwd: Path | None = None, timeout: int = 10) -> str | None:
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def detect_compute() -> dict:
    facts: dict = {"cpus": os.cpu_count(), "slurm": bool(shutil.which("sbatch")), "gpus": [], "other_users_on_gpus": None}
    listing = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    if listing:
        for line in listing.splitlines():
            name, _, memory = line.rpartition(",")
            facts["gpus"].append({"name": name.strip(), "memory_mb": int(memory) if memory.strip().isdigit() else None})
        pids = run(["nvidia-smi", "--query-compute-apps=pid", "--format=csv,noheader"]) or ""
        owners = {run(["ps", "-o", "user=", "-p", pid.strip()]) for pid in pids.splitlines() if pid.strip().isdigit()}
        facts["other_users_on_gpus"] = bool(owners - {None, "", getpass.getuser()})
    return facts


def describe_compute(facts: dict, zh: bool) -> str:
    if facts["gpus"]:
        kinds: dict = {}
        for gpu in facts["gpus"]:
            label = gpu["name"] + (f" {round(gpu['memory_mb'] / 1024)} GB" if gpu["memory_mb"] else "")
            kinds[label] = kinds.get(label, 0) + 1
        text = ("，" if zh else ", ").join(f"{count}× {label}" for label, count in kinds.items())
    else:
        text = f"{facts['cpus']} CPU，未检测到 GPU" if zh else f"{facts['cpus']} CPUs, no GPU detected"
    if facts["slurm"]:
        text += "；有 Slurm" if zh else "; Slurm available"
    if facts["other_users_on_gpus"]:
        text += "；与他人共用，不得抢占或终止他人任务" if zh else "; shared with other users, never preempt or kill their jobs"
    return text


def detect(root: Path) -> dict:
    docs = root / "docs/research"
    count = lambda folder, pattern="*": len(list((root / folder).glob(pattern))) if (root / folder).is_dir() else 0  # noqa: E731
    material = {
        "experiment_log_items": count("experiment_logs"),
        "registered_changes": count("openspec/changes"),
        "decision_records": count("docs/adr", "*.md"),
        "literature_cards": count("docs/literature/cards", "*.md"),
        "result_like_dirs": [name for name in RESULT_DIRS if (root / name).is_dir()],
        "context_md": (root / "CONTEXT.md").is_file(),
        "agents_md": (root / "AGENTS.md").is_file(),
        "claude_md": (root / "CLAUDE.md").is_file(),
    }
    inside = run(["git", "rev-parse", "--is-inside-work-tree"], cwd=root) == "true"
    git = {"is_repo": inside}
    if inside:
        status = run(["git", "status", "--porcelain"], cwd=root, timeout=30)
        git.update(branch=run(["git", "branch", "--show-current"], cwd=root),
                   has_commits=run(["git", "rev-parse", "--verify", "HEAD"], cwd=root) is not None,
                   uncommitted_files=len(status.splitlines()) if status is not None else None,
                   hooks_path=run(["git", "config", "--get", "core.hooksPath"], cwd=root))
    tools = {
        "python": sys.version.split()[0],
        "openspec": shutil.which("openspec"),
        "pdftotext": shutil.which("pdftotext"),
        "bs4": importlib.util.find_spec("bs4") is not None,
        "lxml": importlib.util.find_spec("lxml") is not None,
        "pytest": importlib.util.find_spec("pytest") is not None,
    }
    compute = detect_compute()
    try:
        profile = load_profile(root)
    except (OSError, ValueError, yaml.YAMLError):
        profile = {"initialized": False}
    # The skill text is Chinese-first; the init conversation overrides this with the user's working language.
    language = profile.get("language") if profile.get("initialized") and profile.get("language") in TEXT_DEFAULTS else "zh"
    zh = language == "zh"
    has_history = bool(material["experiment_log_items"] or material["registered_changes"]
                       or material["decision_records"] or material["result_like_dirs"])
    recommended = {
        "mode": "adopt" if has_history else "new",
        "registration": "openspec" if tools["openspec"] else "plain",
        "navigation": in_use(root)["navigation"],
        "language": language,
        "minimum_reproducibility": "R1",
        "experiment_log_hook": in_use(root)["experiment_log_hook"],
        "commit_guard": False,
        "literature_gate": True,
        "python": "python3",
        "compute": describe_compute(compute, zh),
        **{key: TEXT_DEFAULTS[language][key] for key in ("execution_authorization", "default_budget", "independent_review", "research_question")},
    }
    if profile.get("initialized"):  # a re-run keeps what was decided before
        recommended.update({key: profile[key] for key in recommended if key in profile})
    return {
        "suite_version": SUITE_VERSION,
        "profile_exists": bool(profile.get("initialized")),
        "state_documents": {name: (docs / f"{name}.md").is_file()
                            for name in ("CURRENT", "DIRECTION", "ACTIVE_PLAN", "PROGRESS", "CLAIMS", "ARCHIVE")},
        "existing_material": material,
        "git": git,
        "tools": tools,
        "compute": compute,
        "agent_skill_dirs": {".agents/skills": (root / ".agents/skills").is_dir(), ".claude/skills": (root / ".claude/skills").is_dir()},
        "notes": [note for note in (
            None if tools["openspec"] else "openspec CLI not found: recommend plain registration (same layout, built-in check)"
            + ("; the existing openspec/ directory keeps working under it" if (root / "openspec").is_dir() else ""),
            None if tools["bs4"] and tools["lxml"] else "literature skills need the Python packages bs4 and lxml",
            None if tools["pdftotext"] else "literature skills need pdftotext (poppler-utils) for PDF-only papers",
            None if git["is_repo"] else "not a Git repository: runs cannot record a commit, so no run can be registered yet",
            "docs/SUMMARY.md was not written by scripts/gitbook/generate_navigation.py: navigation stays off, because turning it on "
            "would replace that file" if (root / "docs/SUMMARY.md").is_file() and not holds(root / "docs/SUMMARY.md", NAVIGATION_MARKER) else None,
        ) if note],
        "recommended": recommended,
    }


def shown(value) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


def frontmatter_page(fields: dict, body: str) -> str:
    return "---\n" + yaml.safe_dump(fields, allow_unicode=True, sort_keys=False) + "---\n" + body


def skeletons(answers: dict, today: str) -> dict[str, str]:
    """State documents for a repository with no plan yet. Each satisfies the document contract."""
    zh = answers["language"] == "zh"
    words = TEXT_DEFAULTS[answers["language"]]
    next_action = words["adopt_action"] if answers["mode"] == "adopt" else words["first_action"]
    current_body = ("\n# 当前状态\n\n当前没有活动计划。\n\n## 关键事实\n\n## 开放节点\n\n## 下一动作\n\n" + next_action
                    + "\n\n## 事实源\n\n- [方向](DIRECTION.md)、[计划索引](ACTIVE_PLAN.md)、[运行索引](PROGRESS.md)、[主张](CLAIMS.md)、[归档](ARCHIVE.md)、[项目配置](PROFILE.md)\n"
                    if zh else
                    "\n# Current state\n\nNo active plan.\n\n## Key facts\n\n## Open nodes\n\n## Next action\n\n" + next_action
                    + "\n\n## Owners\n\n- [Direction](DIRECTION.md), [plan index](ACTIVE_PLAN.md), [run index](PROGRESS.md), [claims](CLAIMS.md), [archive](ARCHIVE.md), [profile](PROFILE.md)\n")
    direction_body = "\n# " + ("研究方向" if zh else "Research direction") + "\n\n" + "\n\n".join(
        f"## {name}" for name in ("confirmed_mechanisms", "known_boundaries", "open_questions",
                                  "killed_or_deferred_routes", "active_decision_refs", "next_decision")) + "\n"
    claims_body = ("\n# 主张\n\n每条主张一个条目，字段见文档契约：`claim_id`、`claim_type`、`statement`、`status`、`evidence`、`scope`、`forbidden_overclaim`、`related_adr`、`last_verified`。\n"
                   if zh else
                   "\n# Claims\n\nOne entry per claim, fields per the document contract: `claim_id`, `claim_type`, `statement`, `status`, `evidence`, `scope`, `forbidden_overclaim`, `related_adr`, `last_verified`.\n")
    archive = ("# 计划与运行归档\n\n已完成、被替代或放弃的条目从计划索引和运行索引原样移到这里，不删除。\n\n## 归档的计划索引条目\n\n```yaml\nexperiments: []\n```\n\n## 归档的运行记录\n\n```yaml\nruns: []\n```\n"
               if zh else
               "# Plan and run archive\n\nCompleted, superseded or abandoned entries move here unchanged from the live indexes; nothing is deleted.\n\n## Archived plan entries\n\n```yaml\nexperiments: []\n```\n\n## Archived run records\n\n```yaml\nruns: []\n```\n")
    literature = ("# 文献索引\n\n全文缓存在 `docs/literature/.cache/`（不提交）。\n\n## 主张卡\n\n| 论文 | 卡片 | 阅读范围 | 日期 |\n| --- | --- | --- | --- |\n\n## 综述\n\n| 问题 | 综述 | 日期 |\n| --- | --- | --- |\n\n## 检索线索\n\n## 精读台账\n"
                  if zh else
                  "# Literature index\n\nFull texts are cached in `docs/literature/.cache/` (not committed).\n\n## Claim cards\n\n| Paper | Card | Read scope | Date |\n| --- | --- | --- | --- |\n\n## Syntheses\n\n| Question | Synthesis | Date |\n| --- | --- | --- |\n\n## Leads\n\n## Close-reading ledgers\n")
    # The direction page starts declared, with no literature behind it yet: from here on every change
    # to it says what it rests on (research_state.py direction), and the document check fails until it does.
    direction = dict(status="active", last_updated=today, research_question=answers["research_question"],
                     paper_position=("待定" if zh else "to be decided"), literature_ref="none", literature_skip_ref="none",
                     direction_declared_on=today)
    direction["question_sha256"], direction["direction_sha256"] = direction_digests(direction, direction_body)
    return {
        "docs/research/CURRENT.md": frontmatter_page(dict(
            status="no_active_plan", last_updated=today, active_change="none", active_changes=[],
            current_plan="none", current_next_action=next_action, blocked_by="none"), current_body),
        "docs/research/DIRECTION.md": frontmatter_page(direction, direction_body),
        "docs/research/ACTIVE_PLAN.md": frontmatter_page(dict(
            status="no_active_plan", last_updated=today, active_experiment_count=0,
            primary_experiment="none", experiments=[]), "\n# " + ("计划索引" if zh else "Plan index") + "\n"),
        "docs/research/PROGRESS.md": frontmatter_page(dict(
            last_updated=today, active_change="none", active_changes=[], active_run="none",
            status="not_started", runs=[]), "\n# " + ("运行索引" if zh else "Run index") + "\n"),
        "docs/research/CLAIMS.md": frontmatter_page(dict(last_updated=today), claims_body),
        "docs/research/ARCHIVE.md": archive,
        "docs/literature/README.md": literature,
    }


def agents_block(profile: dict) -> str:
    """The rules every agent reads at the start of every session, whatever tool it runs in.

    Kept short, and limited to what must hold before any skill is opened: where to start, how state
    is changed, how a session ends, and what to do when a direction comes up in conversation.
    """
    python = profile.get("python") or "python3"
    zh = profile.get("language") == "zh"
    if zh:
        parts = [f"""## 科研实验流程

恢复科研工作的新会话先运行 `{python} scripts/ops/research_context.py`。它给出项目配置、当前焦点、下一动作和证据路径，末尾的“需要处理”列出上次没做完的事：没记结束的运行、没复核的计划、对不上的文档。先处理这份清单，再开始新的工作。
新实验，以及会产生新研究证据的离线分析，先读 `.agents/skills/research-experiment-loop/SKILL.md`：从 `docs/research/CURRENT.md` 和已索引的计划出发，用 `research-grill` 打磨设计，在测量之前登记并冻结协议。
登记和协议校验不等于执行授权。用户已有的设计与执行决定跨会话、跨代理保留；`design_only` 不得执行。
研究状态用命令改，不手改状态页顶部的字段。计划的每个事件（纳入索引、冻结、授权、完成、归档）对应 `{python} scripts/ops/research_state.py` 的一条命令；运行用 `{python} scripts/ops/research_run_support.py exec --run <运行目录>` 启动，进程结束时由它记录结果并重新校验。命令会同步各页，校验不过就撤回。
结束一轮工作之前运行 `{python} scripts/ops/research_context.py --pending`，输出“无”才算收尾；有剩余事项时处理掉，或向用户说明为什么留着。只读的报告或复核不授权新实验，也不授权状态变更。
历史实验保留原有来源；事后登记必须标明 retrospective。项目的登记方式、授权规则和复核要求见 `docs/research/PROFILE.md`。"""]
        if profile.get("literature_gate"):
            parts.append(f"""## 提出或改变研究方向时

对话涉及提出、完善或改变研究问题、任务类型、核心假设、方法路线或论文定位时适用，包括实验结果出来之后的转向、停止和重开，也包括用户临时提出的新想法。调整阈值或样本量、在同一问题下补对照、修工程问题不算；拿不准按适用处理。

1. 立刻按 `.agents/skills/research-literature-claims/SKILL.md` 派发一次针对该方向的文献检索，不等用户要求。检索是事实核查，与讨论并行。
2. 检索回来之前只给初步看法，并明说“这是未查文献的初步看法，依据只有本项目的结果和这次对话”。不下“可行”“不可行”“已有人做过”“没人做过”这类结论，不把初步看法写进 `docs/research/DIRECTION.md`、`CLAIMS.md` 或决定记录。
3. 综述写入 `docs/literature/syntheses/`，回答五个问题（最接近的先例、对前提不利的结果、难以超过的简单基线、已发表主张之间的矛盾、被默认但未检验的前提），并通过 `{python} scripts/literature/check_synthesis.py <综述>`。
4. 改动方向页后运行 `{python} scripts/ops/research_state.py direction`，冻结设计时运行 `research_state.py freeze`，两处都要说明文献依据。只有用户明确决定跳过时才可以不查，并记录原话和日期。

细则见 `.agents/skills/research-grill/SKILL.md` 的“方向转变先过文献关”。""")
        parts.append(f"""## 文献阅读

文献调研、先例与新颖性核查、“这篇论文到底主张了什么”：读 `.agents/skills/research-literature-claims/SKILL.md`。与用户逐段精读：读 `.agents/skills/research-close-reading/SKILL.md`。
主张来自 `scripts/literature/fetch_paper.py` 取得的全文，不来自摘要或会转述网页的工具；每句引文带全文编号，并通过 `scripts/literature/check_quotes.py`。这两个技能只读：不登记实验，不改研究状态。""")
        if profile.get("experiment_log_hook"):
            parts.append(f"""## 实验日志

新建或修改 `experiment_logs/` 下的结果产物后，在结束本轮之前运行：

```bash
{python} scripts/hooks/experiment_log_hook.py --from-hook --agent <agent>
```

它维护 `experiment_logs/experiment.md`；写索引失败时，待写内容落在 `experiment_logs/unloaded/`。用 `research_run_support.py exec` 启动的运行在结束时会自动执行这一步。""")
    else:
        parts = [f"""## Research experiment workflow

A new session resuming research first runs `{python} scripts/ops/research_context.py`. It prints the project profile, the current focus, the next action and the evidence paths, and ends with "needs attention": what the last session left undone, such as a run whose end was never recorded, a plan not yet reviewed, or documents that disagree. Deal with that list before starting anything new.
For a new experiment, or an offline analysis that produces new research evidence, read `.agents/skills/research-experiment-loop/SKILL.md` first: start from `docs/research/CURRENT.md` and the indexed plans, sharpen the design with `research-grill`, then register and freeze the protocol before measuring anything.
Registration and protocol validation do not grant permission to run. The user's design and execution decisions persist across sessions and agents; `design_only` stays unexecuted.
Change research state with commands, not by editing the fields at the top of the state pages. Each event of a plan (indexing, freezing, authorizing, completing, archiving) is one command of `{python} scripts/ops/research_state.py`; a run is started with `{python} scripts/ops/research_run_support.py exec --run <run directory>`, which records how the process ended and re-checks the documents. The commands keep the pages in step and undo a change that fails the check.
Before ending a turn of work run `{python} scripts/ops/research_context.py --pending`; the work is wrapped up when it prints "nothing". Deal with what remains, or tell the user why it stays. A read-only report or review authorizes neither a new experiment nor a state change.
Historical experiments keep their original provenance; retrospective registration is labelled as such. Registration mode, authorization rule and review requirements are in `docs/research/PROFILE.md`."""]
        if profile.get("literature_gate"):
            parts.append(f"""## When a research direction is proposed or changed

This applies when the conversation proposes, refines or changes the research question, the task, the core hypothesis, the method route or the paper position, including turning, stopping or reopening a route after a result, and including an idea the user has just thought of. Tuning a threshold or a sample size, adding a control under the same question, or fixing an engineering problem does not count; when unsure, treat it as applying.

1. Dispatch a literature search on that direction at once, following `.agents/skills/research-literature-claims/SKILL.md`, without waiting to be asked. A search is fact-checking and runs alongside the discussion.
2. Until it returns, give only a preliminary view and say so: "this is a preliminary view, before any literature check, based only on this project's results and this conversation". Do not conclude that the direction is feasible, infeasible, already done or never done, and do not write a preliminary view into `docs/research/DIRECTION.md`, `CLAIMS.md` or a decision record.
3. Write the survey to `docs/literature/syntheses/`. It answers five questions (the closest precedent, results against the premise, simple baselines that are hard to beat, contradictions between published claims, premises taken for granted) and passes `{python} scripts/literature/check_synthesis.py <survey>`.
4. After changing the direction page run `{python} scripts/ops/research_state.py direction`, and freeze a design with `research_state.py freeze`; both ask what literature the change rests on. The survey is skipped only when the user explicitly decides so, with their words and the date on record.

Details: "方向转变先过文献关" in `.agents/skills/research-grill/SKILL.md`.""")
        parts.append(f"""## Literature reading

For literature surveys, prior-work and novelty checks, or "what does this paper actually claim", read `.agents/skills/research-literature-claims/SKILL.md`. For reading a paper with the user unit by unit, read `.agents/skills/research-close-reading/SKILL.md`.
Claims come from the full text fetched by `scripts/literature/fetch_paper.py`, never from an abstract or a summarising fetch tool; every quote carries its full-text anchor and passes `scripts/literature/check_quotes.py`. Both skills are read-only: they register no experiment and change no research state.""")
        if profile.get("experiment_log_hook"):
            parts.append(f"""## Experiment log

After creating or modifying result artifacts under `experiment_logs/`, run before ending the turn:

```bash
{python} scripts/hooks/experiment_log_hook.py --from-hook --agent <agent>
```

It maintains `experiment_logs/experiment.md`; if the index cannot be written, the pending entry goes to `experiment_logs/unloaded/`. A run started with `research_run_support.py exec` does this by itself when it ends.""")
    return BLOCK_START + "\n" + "\n\n".join(parts) + "\n" + BLOCK_END


def upsert_block(path: Path, block: str) -> str:
    """Insert or refresh the managed block; everything else in the file is left as it is."""
    old = path.read_text(encoding="utf-8") if path.is_file() else ""
    if BLOCK.search(old):
        new = BLOCK.sub(lambda _: block, old, count=1)
    else:
        new = (old.rstrip() + "\n\n" if old.strip() else "") + block + "\n"
    if new == old:
        return "unchanged"
    path.write_text(new, encoding="utf-8")
    return "updated" if old else "created"


def profile_page(root: Path, answers: dict, decisions: dict, material: dict, today: str,
                 explicit: frozenset = frozenset()) -> tuple[str, list[str]]:
    """Return the PROFILE.md text and the settings that changed since the last run.

    ``explicit`` names the settings the answers gave a value for; without the user's words they
    are logged as set but unsourced, never as an accepted default.
    """
    zh = answers["language"] == "zh"
    fields = dict(suite="research-experiment-loop", suite_version=SUITE_VERSION)
    path = root / PROFILE_PATH
    previous = read_frontmatter(path) if path.is_file() else {}
    fields["initialized"] = previous.get("initialized", today)
    fields["last_updated"] = today
    keys = [key for key in SETTINGS if key != "research_question"]
    fields.update({key: answers[key] for key in keys})
    changed = [key for key in keys if previous and previous.get(key) != answers[key]]
    unconfirmed = TEXT_DEFAULTS[answers["language"]]["unconfirmed"]

    def source(key: str) -> str:
        return decisions.get(key) or (TEXT_DEFAULTS[answers["language"]]["unsourced"] if key in explicit else unconfirmed)

    if path.is_file():
        body = path.read_text(encoding="utf-8").split("---", 2)[2]
        if changed or decisions:
            body = body.rstrip() + "\n" + "".join(
                f"| {today} | `{key}` | `{shown(answers[key])}` | {source(key)} |\n"
                for key in dict.fromkeys([*changed, *(k for k in decisions if k in keys)]))
        return frontmatter_page(fields, body), changed
    rows = "".join(f"| {today} | `{key}` | `{shown(answers[key])}` | {source(key)} |\n" for key in keys)
    found = [f"`{name}/`" for name in material["result_like_dirs"]]
    for key, label in (("experiment_log_items", "experiment_logs/"), ("registered_changes", "openspec/changes/"),
                       ("decision_records", "docs/adr/"), ("literature_cards", "docs/literature/cards/")):
        if material[key]:
            found.append(f"`{label}`（{material[key]}）" if zh else f"`{label}` ({material[key]})")
    if zh:
        body = ("\n# 项目配置\n\n本页记录这个项目怎样使用科研技能。上方字段由 `scripts/ops/research_init.py` 写入，技能和脚本读取它们；"
                "要修改时用 research-init 技能重新运行初始化，不直接改脚本或技能。\n\n"
                "## 初始化时已有的材料\n\n" + ("、".join(found) if found else "无") + "\n\n"
                "已有结果保留原始来源。需要把其中某项作为证据引用时做回溯登记，并标明 retrospective。\n\n"
                "## 决定记录\n\n每次初始化或修改配置追加一行。来源一栏写用户原话和日期；没有问过用户的写“" + unconfirmed + "”。\n\n"
                "| 日期 | 设置 | 取值 | 来源 |\n| --- | --- | --- | --- |\n" + rows)
    else:
        body = ("\n# Project profile\n\nHow this project uses the research skills. The fields above are written by "
                "`scripts/ops/research_init.py` and read by the skills and scripts; to change them, re-run initialization "
                "through the research-init skill instead of editing scripts or skills.\n\n"
                "## Material present at initialization\n\n" + (", ".join(found) if found else "none") + "\n\n"
                "Existing results keep their original provenance. Citing one as evidence needs a retrospective registration, labelled as such.\n\n"
                "## Decision log\n\nOne row per initialization or change. The source column holds the user's words and date; "
                "settings the user was not asked about say \"" + unconfirmed + "\".\n\n"
                "| Date | Setting | Value | Source |\n| --- | --- | --- | --- |\n" + rows)
    return frontmatter_page(fields, body), changed


def resolve_answers(root: Path, facts: dict, given: dict) -> dict:
    answers = {**facts["recommended"], **{k: v for k, v in given.items() if k in SETTINGS}}
    unknown = sorted(set(given) - set(SETTINGS) - {"decisions"})
    if unknown:
        raise ValueError("unknown setting(s): " + ", ".join(unknown))
    if answers.get("mode") not in ("new", "adopt"):
        raise ValueError("mode must be new or adopt")
    if answers["language"] not in TEXT_DEFAULTS:
        raise ValueError("language must be zh or en")
    for key in ("execution_authorization", "default_budget", "independent_review", "research_question"):
        if key not in given and facts["recommended"].get(key) in {TEXT_DEFAULTS[lang][key] for lang in TEXT_DEFAULTS}:
            answers[key] = TEXT_DEFAULTS[answers["language"]][key]  # follow a language chosen in the answers
    errors = profile_errors(answers)
    if errors:
        raise ValueError("; ".join(errors))
    return answers


def apply(root: Path, given: dict, dry_run: bool = False) -> list[str]:
    facts = detect(root)
    answers = resolve_answers(root, facts, given)
    decisions = given.get("decisions") or {}
    if not isinstance(decisions, dict):
        raise ValueError("decisions must map a setting to the user's words")
    today = dt.date.today().isoformat()
    report = []
    page, changed = profile_page(root, answers, decisions, facts["existing_material"], today,
                                 explicit=frozenset(given) - {"decisions"})
    planned: list[tuple[str, str, str]] = []  # (path, text, policy)
    planned.append((PROFILE_PATH, page, "profile"))
    planned += [(path, text, "create") for path, text in skeletons(answers, today).items()]
    for path, text, policy in planned:
        target = root / path
        if policy == "create" and target.exists():
            report.append(f"kept      {path}")
            continue
        action = "updated  " if target.exists() else "created  "
        if target.exists() and target.read_text(encoding="utf-8") == text:
            action = "unchanged"
        elif not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        report.append(f"{action} {path}" + (f" ({', '.join(changed)})" if policy == "profile" and changed else ""))
    block = agents_block(answers)
    if dry_run:
        report.append("would refresh the managed block in AGENTS.md")
    else:
        report.append(f"{upsert_block(root / 'AGENTS.md', block):<9} AGENTS.md (managed block)")
        claude = root / "CLAUDE.md"
        if not claude.exists():
            claude.write_text("@AGENTS.md\n", encoding="utf-8")
            report.append("created   CLAUDE.md (imports AGENTS.md)")
        elif "AGENTS.md" not in claude.read_text(encoding="utf-8"):
            report.append("note      CLAUDE.md exists and does not mention AGENTS.md: add the line `@AGENTS.md` so Claude Code reads the same rules")
        ignore = root / ".gitignore"
        lines = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
        missing = [entry for entry in ("docs/literature/.cache/", "experiment_logs/unloaded/", "__pycache__/") if entry not in lines]
        if missing:
            ignore.write_text("\n".join(lines + missing) + "\n", encoding="utf-8")
            report.append(f"updated   .gitignore ({', '.join(missing)})")
        if answers["commit_guard"] and facts["git"]["is_repo"]:
            hooks = facts["git"].get("hooks_path")
            if hooks in (None, "", "scripts/hooks/git"):
                subprocess.run(["git", "config", "core.hooksPath", "scripts/hooks/git"], cwd=root, check=False)
                report.append("set       git core.hooksPath = scripts/hooks/git (commit guard)")
            else:
                report.append(f"note      git core.hooksPath is already {hooks}: call scripts/ops/check_research_commit.py from your own pre-commit hook")
        elif not answers["commit_guard"] and facts["git"].get("hooks_path") == "scripts/hooks/git":
            report.append("note      the commit guard is off in the profile but git core.hooksPath still points to scripts/hooks/git; "
                          "turn it off with `git config --unset core.hooksPath`")
    if answers["registration"] == "openspec" and not (root / "openspec").is_dir():
        report.append("next      run `openspec init --tools <claude,codex>` once before the first registration")
    if answers["registration"] == "openspec" and not facts["tools"]["openspec"]:
        report.append("warning   registration is openspec but the openspec CLI is not on PATH")
    if answers["navigation"] == "gitbook" and not (root / "scripts/gitbook/generate_navigation.py").is_file():
        report.append("warning   navigation is gitbook but scripts/gitbook/generate_navigation.py is missing; re-run install.py from the suite checkout")
    if answers["experiment_log_hook"] and not (root / "scripts/hooks/experiment_log_hook.py").is_file():
        report.append("warning   the experiment log hook is on but scripts/hooks/experiment_log_hook.py is missing; re-run install.py from the suite checkout")
    return report


FILLED = {
    "proposal.md": "## Why\n\nSelf-check probe.\n\n## What Changes\n\n- A probe measurement.\n",
    "design.md": "## Context\n\nSelf-check probe design.\n",
    "tasks.md": "## 1. Probe\n\n- [ ] 1.1 Probe task\n",
    "specs/probe/spec.md": "## ADDED Requirements\n\n### Requirement: Probe\nThe protocol SHALL be probed.\n\n#### Scenario: Probe\n- **WHEN** probed\n- **THEN** it holds\n",
}


def selfcheck(root: Path) -> list[tuple[bool, str]]:
    """Show that this installation, with this profile, rejects the failures the workflow exists to prevent."""
    sys.path.insert(0, str(root / "scripts/ops"))
    from check_research_docs import check
    import research_run_support as support

    results = []
    errors, _, _ = check(root)
    results.append((not errors, "research documents pass the check" if not errors
                    else "research documents fail the check: " + "; ".join(errors[:3])))
    profile = load_profile(root)
    with tempfile.TemporaryDirectory(prefix="research-selfcheck-") as temp:
        probe = Path(temp)
        # Copy only what the validator requires to exist; a project's own scripts and data stay out of the probe.
        for name in (*WORKFLOW_FILES, *(f".agents/skills/research-experiment-{suffix}/SKILL.md" for suffix in SKILLS)):
            if (root / name).is_file():
                (probe / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / name, probe / name)
        answers = resolve_answers(probe, detect(probe), {key: profile[key] for key in (*CHOICES, *BOOLEANS, "python") if key in profile})
        for path, text in skeletons(answers, dt.date.today().isoformat()).items():
            (probe / path).parent.mkdir(parents=True, exist_ok=True)
            (probe / path).write_text(text, encoding="utf-8")
        (probe / PROFILE_PATH).write_text((root / PROFILE_PATH).read_text(encoding="utf-8") if (root / PROFILE_PATH).is_file()
                                          else frontmatter_page({**answers}, ""), encoding="utf-8")
        change = probe / "openspec/changes/selfcheck-probe"
        for name, text in FILLED.items():
            (change / name).parent.mkdir(parents=True, exist_ok=True)
            (change / name).write_text(text, encoding="utf-8")
        docs = probe / "docs/research"

        def write_state(plan: dict, runs: list, current_status: str, progress_status: str = "not_started", active_run: str = "none"):
            pages = {
                "CURRENT": dict(status=current_status, last_updated="2000-01-01", active_change="selfcheck-probe",
                                active_changes=["selfcheck-probe"], current_plan="docs/research/ACTIVE_PLAN.md",
                                current_next_action="probe", blocked_by="none"),
                "ACTIVE_PLAN": dict(status=plan["status"], last_updated="2000-01-01", active_experiment_count=1,
                                    primary_experiment="selfcheck-probe", experiments=[plan]),
                "PROGRESS": dict(last_updated="2000-01-01", active_change="selfcheck-probe", active_changes=["selfcheck-probe"],
                                 active_run=active_run, status=progress_status, runs=runs),
            }
            for name, fields in pages.items():
                (docs / f"{name}.md").write_text(frontmatter_page(fields, ""), encoding="utf-8")

        def problems() -> str:
            return "\n".join(validate(probe, check_openspec=False, registration="plain")[0])

        base = dict(experiment_id="selfcheck-probe", openspec_change_id="selfcheck-probe", status="design_only",
                    execution_authorized=False, plan_path="openspec/changes/selfcheck-probe")
        write_state(base, [], "planning")
        found = problems()
        results.append((not found, "a registered design-only plan is accepted without any run" if not found
                        else "a clean design-only plan is rejected: " + found.splitlines()[0]))

        write_state({**base, "execution_authorized": True}, [], "planning")
        results.append(("design_only must retain execution_authorized: false" in problems(),
                        "a design-only plan cannot carry execution authorization"))

        frozen = {**base, "status": "frozen", "design_confirmed": True, "protocol_frozen": True,
                  "design_decision_ref": "openspec/changes/selfcheck-probe/design.md",
                  "protocol_sha256": protocol_digest(change)}
        manifest = dict(run_id="probe-run", openspec_change_id="selfcheck-probe", experiment_id="selfcheck-probe",
                        status="preflight", protocol_sha256=frozen["protocol_sha256"])
        (probe / "probe-run.json").write_text(json.dumps(manifest), encoding="utf-8")
        run_record = dict(run_id="probe-run", openspec_change_id="selfcheck-probe", status="preflight",
                          manifest_path="probe-run.json")
        write_state(frozen, [run_record], "frozen", progress_status="preflight", active_run="probe-run")
        results.append(("starting a run requires execution authorization" in problems(),
                        "a run cannot be indexed for a plan that was never authorized"))

        write_state(frozen, [], "frozen")
        try:
            support.authorized_plan(probe, "selfcheck-probe")
            refused = False
        except PermissionError:
            refused = True
        results.append((refused, "the run helper refuses to create a run without authorization"))

        (change / "design.md").write_text("## Context\n\nEdited after the freeze.\n", encoding="utf-8")
        results.append(("frozen protocol hash mismatch" in problems(), "editing a frozen protocol is detected"))
    return results


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("detect", help="print facts and recommended answers as JSON")
    write = commands.add_parser("apply", help="write the profile, missing state documents and the AGENTS.md block")
    source = write.add_mutually_exclusive_group(required=True)
    source.add_argument("--answers", type=Path, help="YAML file of settings; may hold a `decisions` map of the user's words")
    source.add_argument("--defaults", action="store_true", help="accept every recommended answer")
    write.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override one setting")
    write.add_argument("--dry-run", action="store_true")
    commands.add_parser("selfcheck", help="check the documents and the guard rails")
    args = cli.parse_args()
    root = args.root.resolve()
    try:
        if args.action == "detect":
            print(json.dumps(detect(root), ensure_ascii=False, indent=2))
            return 0
        if args.action == "apply":
            given = {} if args.defaults else (yaml.safe_load(args.answers.read_text(encoding="utf-8")) or {})
            if not isinstance(given, dict):
                raise ValueError("the answers file must be a mapping")
            for item in args.set:
                key, separator, value = item.partition("=")
                if not separator:
                    raise ValueError(f"--set needs KEY=VALUE, got {item}")
                given[key.strip()] = yaml.safe_load(value)
            print("\n".join(apply(root, given, dry_run=args.dry_run)))
            return 0
        results = selfcheck(root)
        for passed, text in results:
            print(("PASS  " if passed else "FAIL  ") + text)
        return int(not all(passed for passed, _ in results))
    except (OSError, ValueError, KeyError, yaml.YAMLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
