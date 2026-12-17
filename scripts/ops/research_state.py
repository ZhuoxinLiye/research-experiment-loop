#!/usr/bin/env python3
"""Change research state with one command per event; this script keeps the pages in step.

Plans live in the plan index (docs/research/ACTIVE_PLAN.md) and runs in their manifests. The fields
that repeat them at the top of CURRENT.md, ACTIVE_PLAN.md and PROGRESS.md are derived here, so
nobody edits the same fact in three files. Every command checks the documents after writing and
puts each file back if it introduced a problem. Nothing here runs an experiment or decides for the
user: `freeze`, `authorize` and `amend` record a decision already made and need the file that holds it.

  research_state.py sync [--check]              recompute the derived fields, e.g. after a hand edit
  research_state.py add <id> [--change ID | --draft PATH] [--status S] [--primary]
  research_state.py stage <id> <status> [--change ID]      move between design states
  research_state.py freeze <id> --decision PATH[#anchor] (--literature SURVEY | --literature-skipped PATH | --same-direction-as ID|DIRECTION)
  research_state.py authorize <id> --decision PATH[#anchor]
  research_state.py amend <id> --decision PATH[#anchor]    re-freeze after a change the user approved
  research_state.py complete <id> --findings PATH --reproducibility PATH --level R1 [--exception PATH]
  research_state.py close <id> --as superseded|abandoned --note TEXT
  research_state.py archive <id> [<id> ...] | --finished   move finished plans and their runs to ARCHIVE.md
  research_state.py focus <id>                  make it the primary plan
  research_state.py next "one verifiable action"
  research_state.py block "what is in the way"  |  unblock
  research_state.py rotate CURRENT              move a page's body to a dated snapshot and start it afresh
  research_state.py direction (--literature SURVEY | --literature-skipped PATH | --same-direction) [--question TEXT] [--position TEXT]
                                                after changing DIRECTION.md: what literature the change rests on

The commands that change a plan also take --next "..." to set the next action in the same step.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_research_docs import FINISHED, archive_records, check  # noqa: E402
from research_profile import load_profile  # noqa: E402
from validate_research_loop import (CURRENT_STATES, LEVELS, direction_digests, protocol_digest,  # noqa: E402
                                    registration_errors, unset)

ROOT = Path(__file__).resolve().parents[2]
DOCS = "docs/research"
PAGES = ("CURRENT", "ACTIVE_PLAN", "PROGRESS")
ROTATABLE = (*PAGES, "DIRECTION")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FRONT = re.compile(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", re.S)
DESIGN_STATES = ("draft", "grilling", "design_only", "awaiting_user", "openspec_proposed", "openspec_validated")
UNVALIDATED = ("awaiting_user", "openspec_proposed")  # a registration in these states may not validate yet
STARTED = ("running", "checkpointed", "interrupted", "completed", "invalid")
OPEN_RUNS = ("preflight", "running", "checkpointed", "blocked")
# Which plan becomes primary when the current one leaves the index: the one closest to needing work.
RANK = ("active", "frozen", "completed", "openspec_validated", "openspec_proposed", "awaiting_user", "design_only",
        "grilling", "draft", "superseded", "abandoned")
AUTO_BLOCK = re.compile(r"run (\S+): ")  # how a blocker copied from a blocked run is recognised, so it can be cleared again
FENCE = re.compile(r"(^```[^\n]*\n.*?^```[^\n]*$)", re.M | re.S)


class StateError(Exception):
    """The request cannot be applied; nothing was written."""


# ------------------------------------------------------------------ files

def read_page(path: Path) -> tuple[dict, str]:
    """Frontmatter and body of a page. The body is everything after the closing '---' line."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise StateError(f"{path}: {exc.strerror or exc}") from None
    match = FRONT.match(text)
    try:
        data = yaml.safe_load(match.group(1)) if match else None
    except yaml.YAMLError as exc:
        raise StateError(f"{path}: {exc}") from None
    if not isinstance(data, dict):
        raise StateError(f"{path}: missing YAML frontmatter")
    return data, text[match.end():]


class Plain(yaml.SafeDumper):
    """Writes every value out in full: one date used in two fields is two dates, not an anchor and an alias."""

    def ignore_aliases(self, data) -> bool:
        return True


def front_text(front: dict) -> str:
    return "---\n" + yaml.dump(front, Dumper=Plain, allow_unicode=True, sort_keys=False, width=4096) + "---\n"


def page_text(front: dict, body: str) -> str:
    return front_text(front) + body


def write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def lock_path(root: Path) -> Path:
    """Inside the Git directory, so the lock never shows up as a change; elsewhere when there is none."""
    git = root / ".git"
    if git.is_dir():
        return git / "research-state.lock"
    try:
        pointer = git.read_text(encoding="utf-8").strip()  # a linked worktree: "gitdir: <path>"
        folder = root / pointer.split(":", 1)[1].strip()
        if pointer.startswith("gitdir:") and folder.is_dir():
            return folder / "research-state.lock"
    except (OSError, IndexError):
        pass
    return Path(tempfile.gettempdir()) / f"research-state-{hashlib.sha256(str(root).encode()).hexdigest()[:16]}.lock"


_held = 0


@contextlib.contextmanager
def locked(root: Path, wait: float = 30.0):
    """One writer at a time among the suite's own commands: runners checkpoint in parallel.

    Advisory and best effort. Where the platform or the filesystem has no such lock, or another
    process keeps it for longer than ``wait`` seconds, the command goes ahead: every write is still
    an atomic rename, and the document check reports what a lost update leaves behind.
    """
    global _held
    if _held:  # already ours: a command that calls another
        yield
        return
    handle = None
    try:
        import fcntl
        handle = open(lock_path(Path(root).resolve()), "a")
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    break
                time.sleep(0.05)
    except (ImportError, OSError):
        pass
    _held = 1
    try:
        yield
    finally:
        _held = 0
        if handle:
            handle.close()


# ------------------------------------------------------------------ derived fields

def registered(plan: dict) -> bool:
    change = plan.get("openspec_change_id")
    return isinstance(change, str) and not unset(change) and bool(SLUG.fullmatch(change))


def shown(value) -> str:
    if isinstance(value, list):
        return "[" + ", ".join(map(str, value[:3])) + (f", … {len(value)} in all" if len(value) > 3 else "") + "]"
    text = " ".join(str(value).split())
    return text if len(text) <= 80 else text[:79] + "…"


def entries(page: dict, key: str, label: str) -> list[dict]:
    value = page.get(key)
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise StateError(f"{label} must be a list of entries")
    return value


def derive(front: dict, prefer_run: str | None = None, carry_next: bool = False) -> list[str]:
    """Recompute every field that restates the plan index or the run index. Returns what changed.

    A frozen, authorized plan becomes active once one of its runs has started; the primary plan is
    kept while it is indexed; the three pages agree on the primary change, the set of registered
    changes, the primary run and its status; CURRENT is blocked while the primary run is, or while
    someone recorded a blocker by hand. With ``carry_next`` (a checkpoint), a primary run that
    changes status puts its own next action on the front page: a run that ends at night should not
    leave yesterday's instruction standing. A value that already says the right thing is left as
    it is written, so a project that kept these fields by hand sees no churn.
    """
    current, index, progress = (front[name] for name in PAGES)
    plans = entries(index, "experiments", "ACTIVE_PLAN.experiments")
    runs = entries(progress, "runs", "PROGRESS.runs")
    changes: list[str] = []

    def put(page: str, key: str, value, same=None) -> None:
        old = front[page].get(key)
        if key in front[page] and (old == value or (same is not None and same(old))):
            return
        changes.append(f"{page}.{key}: {shown(old)} -> {shown(value)}")
        front[page][key] = value

    for plan in plans:
        if (plan.get("status") == "frozen" and plan.get("execution_authorized") is True and registered(plan)
                and any(run.get("openspec_change_id") == plan["openspec_change_id"] and run.get("status") in STARTED
                        for run in runs)):
            changes.append(f"{plan.get('experiment_id')}: frozen -> active (a run has started)")
            plan["status"] = "active"
    primary_id = index.get("primary_experiment")
    if primary_id not in [plan.get("experiment_id") for plan in plans]:
        primary_id = min(plans, key=lambda p: RANK.index(p["status"]) if p.get("status") in RANK else len(RANK)
                         ).get("experiment_id") if plans else "none"
    primary = next((plan for plan in plans if plan.get("experiment_id") == primary_id), None)
    put("ACTIVE_PLAN", "primary_experiment", primary_id)
    put("ACTIVE_PLAN", "status", primary.get("status") if primary else "no_active_plan")
    put("ACTIVE_PLAN", "active_experiment_count", len(plans))

    change = (primary.get("openspec_change_id") or "none") if primary else "none"
    active = [plan["openspec_change_id"] for plan in plans if registered(plan)]
    mine = [run for run in runs if primary and registered(primary) and run.get("openspec_change_id") == change]
    names = [run.get("run_id") for run in mine]
    selected = prefer_run if prefer_run in names else progress.get("active_run") if progress.get("active_run") in names \
        else names[-1] if names else "none"
    run = next((item for item in mine if item.get("run_id") == selected), None)
    moved = bool(run) and progress.get("status") != run.get("status")

    def same_changes(old) -> bool:  # the contract asks for the same set; the order is the writer's
        return isinstance(old, list) and sorted(map(str, old)) == sorted(active)

    put("PROGRESS", "active_change", change)
    put("PROGRESS", "active_changes", list(active), same_changes)
    put("PROGRESS", "active_run", selected)
    put("PROGRESS", "status", run.get("status") if run else "not_started")
    if moved and carry_next and not unset(run.get("next_action")):
        put("CURRENT", "current_next_action", " ".join(str(run["next_action"]).split()))

    blocker = current.get("blocked_by")
    copied = isinstance(blocker, str) and AUTO_BLOCK.match(blocker)
    if run and run.get("status") == "blocked":
        if unset(blocker) or copied:
            blocker = f"run {selected}: {run.get('last_verified_progress') or 'blocked'}"
    elif copied:
        blocker = "none"
    blocker = "none" if unset(blocker) else blocker
    put("CURRENT", "status", "no_active_plan" if not plans else "blocked" if blocker != "none"
        else CURRENT_STATES.get(primary.get("status"), "planning"))
    put("CURRENT", "blocked_by", blocker)
    put("CURRENT", "active_change", change)
    put("CURRENT", "active_changes", list(active), same_changes)
    put("CURRENT", "current_plan", f"{DOCS}/ACTIVE_PLAN.md#{primary_id}" if primary else "none",
        (lambda old: old == f"{DOCS}/ACTIVE_PLAN.md") if primary else None)  # the index without an anchor also points there
    return changes


class State:
    """The three live pages, read once and written back together."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.docs = self.root / DOCS
        self.front, self.body, self.comments = {}, {}, {}
        for name in PAGES:
            self.front[name], self.body[name] = read_page(self.docs / f"{name}.md")
            head = FRONT.match((self.docs / f"{name}.md").read_text(encoding="utf-8")).group(1)
            self.comments[name] = sum(bool(re.match(r"\s*#", line)) for line in head.splitlines())
        self.saved = copy.deepcopy((self.front, self.body))
        self.files: dict[Path, str] = {}  # other files this change writes
        self.also: list[Path] = []        # files a follow-up step may rewrite; restored with the rest
        self.after: list = []             # follow-up steps, run after the pages are written
        self.notes: list[str] = []        # what the follow-up steps have to say
        self.today = dt.date.today()
        try:
            self.profile = load_profile(self.root)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise StateError(str(exc)) from None

    @property
    def plans(self) -> list[dict]:
        return entries(self.front["ACTIVE_PLAN"], "experiments", "ACTIVE_PLAN.experiments")

    @property
    def runs(self) -> list[dict]:
        return entries(self.front["PROGRESS"], "runs", "PROGRESS.runs")

    def plan(self, experiment_id: str) -> dict:
        found = [plan for plan in self.plans if plan.get("experiment_id") == experiment_id]
        if len(found) != 1:
            raise StateError(f"{experiment_id}: {'more than once' if found else 'not'} in the plan index ({DOCS}/ACTIVE_PLAN.md); "
                             "list the plans with scripts/ops/research_context.py --plans")
        return found[0]

    def runs_of(self, plan: dict) -> list[dict]:
        return [run for run in self.runs if registered(plan) and run.get("openspec_change_id") == plan["openspec_change_id"]]

    def change_dir(self, plan: dict) -> Path:
        if not registered(plan):
            raise StateError(f"{plan.get('experiment_id')}: not registered yet (no change id). Register the protocol, then: "
                             f"stage {plan.get('experiment_id')} <status> --change <change-id>")
        folder = self.root / "openspec/changes" / plan["openspec_change_id"]
        if not folder.is_dir():
            raise StateError(f"{plan.get('experiment_id')}: no registration at {folder.relative_to(self.root)}")
        return folder

    def registration_problems(self, plan: dict) -> list[str]:
        return registration_errors(self.root, self.change_dir(plan), plan["openspec_change_id"], self.profile.get("registration"))

    def evidence(self, value: str, flag: str, missing: str) -> str:
        """A repository-relative file with content, as the document check will require."""
        path = (self.root / str(value).split("#", 1)[0]).resolve()
        if not path.is_relative_to(self.root):
            raise StateError(f"{flag}: give a path inside the repository, relative to its root")
        if not path.is_file() or not path.stat().st_size:
            raise StateError(f"{flag}: {value} is not a file with content; {missing}")
        return str(value)

    def save(self, prefer_run: str | None = None, carry_next: bool = False) -> list[str]:
        changes = derive(self.front, prefer_run, carry_next)
        old_front, old_body = self.saved
        for name in PAGES:
            if self.front[name] != old_front[name]:
                self.front[name]["last_updated"] = self.today
            elif self.body[name] == old_body[name]:
                continue
            write_text(self.docs / f"{name}.md", page_text(self.front[name], self.body[name]))
            if self.comments[name]:  # said once: after this write there are none left to lose
                changes.append(f"note: {self.comments[name]} comment line(s) in the YAML at the top of {DOCS}/{name}.md were not kept; "
                               "the scripts write that block, so put remarks in the text below it")
        for path, text in self.files.items():
            write_text(path, text)
        return changes


def summarize(changes: list[str]) -> list[str]:
    """Derived changes in one line: the count, and the status changes spelled out."""
    fields = [change for change in changes if change.split(".", 1)[0] in PAGES]
    told = [change for change in fields if ".status:" in change or ".current_next_action:" in change]
    line = [f"summary fields brought in step: {len(fields)} (" + "; ".join(told or ["no status changed"]) + ")"] if fields else []
    return [change for change in changes if change not in fields] + line


def apply(root: Path, action, *, prefer_run: str | None = None,
          validate: bool = True) -> tuple[list[str], list[str], list[str]]:
    """Run ``action(state)`` under the lock, write, check, and restore every file if a new problem appeared.

    Returns (what the action reports, the derived changes, problems that were there before and still
    are). Problems the project already had do not stop a change; only the ones it would add do.
    """
    root = Path(root).resolve()
    with locked(root):
        earlier = check(root, check_openspec=False)[0] if validate else []
        state = State(root)
        changes = derive(state.front)  # so the action sees what the pages will say, e.g. a plan a run has made active
        report = list(action(state) or [])
        touched = [state.docs / f"{name}.md" for name in PAGES] + list(state.files) + state.also
        backup = {path: path.read_bytes() if path.is_file() else None for path in touched}
        try:
            changes += state.save(prefer_run)
            for step in state.after:
                step()
            report += state.notes
            now = check(root, check_openspec=False)[0] if validate else []
            added = [error for error in now if error not in earlier]
            if added:
                raise StateError("not applied: it would leave the documents inconsistent\n  " + "\n  ".join(added))
        except BaseException:
            for path, data in backup.items():
                if data is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(data)
            raise
        return report, changes, now


def put_run(progress: dict, record: dict) -> None:
    runs = entries(progress, "runs", "PROGRESS.runs") if progress.get("runs") else []
    for position, old in enumerate(runs):
        if old.get("run_id") == record["run_id"]:
            runs[position] = {**old, **record}  # keys someone added to the index entry by hand stay
            break
    else:
        runs.append(record)
    progress["runs"] = runs


def record_run(root: Path, record: dict) -> list[str]:
    """Put a run's record in the run index and bring the summary fields in step.

    Called by every checkpoint. A checkpoint states a fact, so nothing is validated and nothing is
    refused here: when the other pages cannot be read, the run index alone is still kept current.
    """
    root = Path(root).resolve()
    with locked(root):
        try:
            state = State(root)
            put_run(state.front["PROGRESS"], record)
            return state.save(prefer_run=record["run_id"], carry_next=True)
        except StateError as problem:
            path = root / DOCS / "PROGRESS.md"
            front, body = read_page(path)
            put_run(front, record)
            if front.get("active_change") == record.get("openspec_change_id"):
                front.update(active_run=record["run_id"], status=record.get("status"))
            front["last_updated"] = dt.date.today()
            write_text(path, page_text(front, body))
            return [f"warning: only the run index was updated ({problem}); run scripts/ops/research_state.py sync once that is fixed"]


# ------------------------------------------------------------------ the events

def add(state: State, experiment: str, change: str | None = None, draft: str | None = None,
        status: str | None = None, primary: bool = False) -> list[str]:
    if any(plan.get("experiment_id") == experiment for plan in state.plans):
        raise StateError(f"{experiment}: already in the plan index")
    if draft:
        if change:
            raise StateError("give --change for a registered protocol or --draft for a draft file, not both")
        if status not in (None, "draft", "grilling"):
            raise StateError("an unregistered draft is indexed as draft or grilling; register it before any other state")
        plan = dict(experiment_id=experiment, status=status or "draft", openspec_change_id="none", openspec_validation="not_run",
                    plan_path=state.evidence(draft, "--draft", "write the draft first"))
    else:
        plan = dict(experiment_id=experiment, status=status or "design_only", openspec_change_id=change or experiment)
        if not registered(plan):
            raise StateError(f"{plan['openspec_change_id']}: a change id is lowercase words joined by hyphens")
        folder = state.change_dir(plan)
        found = state.registration_problems(plan)
        if found and plan["status"] not in UNVALIDATED:
            raise StateError(f"{experiment}: the registration does not validate yet; fix it, or index it with "
                             "--status openspec_proposed\n  " + "\n  ".join(found))
        plan.update(openspec_validation="failed" if found else "passed", plan_path=folder.relative_to(state.root).as_posix())
    plan.update(design_confirmed=False, protocol_frozen=False, protocol_sha256="none", design_decision_ref="none",
                execution_authorized=False, execution_decision_ref="none", findings_path="none", reproducibility_path="none")
    state.plans.append(plan)
    if primary:
        state.front["ACTIVE_PLAN"]["primary_experiment"] = experiment
    return [f"{experiment}: indexed as {plan['status']}; execution is not authorized"]


def stage(state: State, experiment: str, status: str, change: str | None = None) -> list[str]:
    plan = state.plan(experiment)
    if plan.get("protocol_frozen") is True or plan.get("status") not in DESIGN_STATES:
        raise StateError(f"{experiment}: {plan.get('status')}; a frozen or finished plan does not go back to a design state. "
                         "Use amend for a change the user approved, or close it and register a new plan")
    if change:
        plan.update(openspec_change_id=change)
        if not registered(plan):
            raise StateError(f"{change}: a change id is lowercase words joined by hyphens")
        plan["plan_path"] = state.change_dir(plan).relative_to(state.root).as_posix()
    if registered(plan):
        found = state.registration_problems(plan)
        if found and status not in UNVALIDATED:
            raise StateError(f"{experiment}: the registration does not validate, so it cannot be {status}\n  " + "\n  ".join(found))
        plan["openspec_validation"] = "failed" if found else "passed"
    elif status not in ("draft", "grilling"):
        raise StateError(f"{experiment}: an unregistered draft can only be draft or grilling; give --change <change-id> once it is registered")
    old, plan["status"] = plan.get("status"), status
    return [f"{experiment}: {old} -> {status}"]


GATE_OPTIONS = (
    "  --literature docs/literature/syntheses/<survey>.md   a change of direction, surveyed (the survey is checked)\n"
    "  --literature-skipped PATH[#anchor]                   a change of direction; the user decided to skip the survey\n")


def surveyed(state: State, literature: str, label: str) -> tuple[str, list[str]]:
    """The survey passes check_synthesis.py, or the request stops here. Returns (reference, what the check noted)."""
    reference = state.evidence(literature, "--literature", "write the survey first (the research-literature-claims skill)")
    script = state.root / "scripts/literature/check_synthesis.py"
    if not script.is_file():
        raise StateError("scripts/literature/check_synthesis.py is missing; re-run install.py from the suite checkout")
    done = subprocess.run([sys.executable, str(script), reference.split("#", 1)[0], "--root", str(state.root)],
                          cwd=state.root, capture_output=True, text=True)
    lines = [line for line in done.stdout.splitlines() if line.startswith(("ERROR:", "NOTE:"))]
    if done.returncode:
        raise StateError(f"{label}: the survey does not pass the literature gate yet\n  "
                         + "\n  ".join(line for line in lines if line.startswith("ERROR:")) + (done.stderr and "\n  " + done.stderr.strip()))
    return reference, ["survey: " + line[6:] for line in lines if line.startswith("NOTE:")]


def direction_page(state: State) -> tuple[Path, dict, str]:
    path = state.docs / "DIRECTION.md"
    front, body = read_page(path)
    return path, front, body


def direction_basis(state: State, name: str, current: dict) -> tuple[str, str] | None:
    """What literature the named direction rests on: ("survey" | "skipped", reference); None when nothing is on record.

    ``name`` is an indexed or archived plan, followed through the plans it continues in turn, or
    DIRECTION for the direction page.
    """
    try:
        archived = archive_records((state.docs / "ARCHIVE.md").read_text(encoding="utf-8"))["experiments"]
    except (OSError, ValueError, yaml.YAMLError):
        archived = []
    plans = {plan.get("experiment_id"): plan for plan in [*archived, *state.plans] if isinstance(plan, dict) and plan is not current}
    seen: set[str] = set()
    while name not in seen:
        seen.add(name)
        if name == "DIRECTION":
            _, source, body = direction_page(state)
            if "direction_sha256" in source and direction_digests(source, body)[1] != source["direction_sha256"]:
                raise StateError("--same-direction-as DIRECTION: the direction page changed since its literature basis was declared; "
                                 "declare it first with research_state.py direction")
        elif name in plans:
            source = plans[name]
        else:
            raise StateError(f"--same-direction-as: {name} is neither an indexed or archived plan nor DIRECTION (the direction page)")
        for kind, key in (("survey", "literature_ref"), ("skipped", "literature_skip_ref")):
            if not unset(source.get(key)):
                return kind, str(source[key])
        name = source.get("continues_direction_of")
        if unset(name):
            return None
    return None


def literature_gate(state: State, plan: dict, folder: Path, literature: str | None, skipped: str | None,
                    same_as: str | None) -> list[str]:
    """Record how a design stands to the literature gate. A project that keeps the gate has to say.

    The question is asked here, at the freeze, because that is the last moment a direction can
    still be changed cheaply; the survey itself belongs to the discussion that led to the design.
    """
    experiment = plan.get("experiment_id")
    given = [flag for flag, value in (("--literature", literature), ("--literature-skipped", skipped),
                                      ("--same-direction-as", same_as)) if value]
    if len(given) > 1:
        raise StateError("give one of " + ", ".join(given) + ", not several")
    if not given:
        if state.profile.get("literature_gate"):
            raise StateError(
                f"{experiment}: this project keeps the literature gate, so a freeze says how the design stands to it. Give one of:\n"
                + GATE_OPTIONS +
                "  --same-direction-as <experiment-id | DIRECTION>      same research question, task, core hypothesis, method route\n"
                "                                                       and paper position as that earlier plan or the direction page")
        return []
    try:
        design = (folder / "design.md").read_text(encoding="utf-8")
    except OSError:
        design = ""
    if same_as:
        basis = direction_basis(state, same_as, plan)
        if basis is None:
            raise StateError(
                f"{experiment}: {same_as} has no literature basis on record, neither a survey nor the user's decision to skip one, "
                "so there is nothing to continue from. Give one of:\n" + GATE_OPTIONS +
                "or declare what the direction page rests on (research_state.py direction ...) and continue from DIRECTION")
        plan.update(direction_change=False, continues_direction_of=same_as)
        return [f"{experiment}: continues the direction of {same_as}, " + (
            f"surveyed in {basis[1]}" if basis[0] == "survey" else
            f"which has no literature survey (the user's decision to skip it: {basis[1]})")]
    plan["direction_change"] = True
    if skipped:
        plan["literature_skip_ref"] = state.evidence(skipped, "--literature-skipped", "save the user's words deciding to skip the survey there first")
        if "文献未核查" not in design and "literature not checked" not in design.lower():
            raise StateError(f"{experiment}: the survey is skipped, so design.md has to say so in its prior-work section: "
                             "'文献未核查' / 'literature not checked', with the user's words and date")
        return [f"{experiment}: a change of direction without a literature survey, by the user's decision in {skipped}"]
    reference, notes = surveyed(state, literature, experiment)
    survey = Path(reference.split("#", 1)[0])
    if survey.name not in design:
        raise StateError(f"{experiment}: design.md does not link {survey.name}; its prior-work section links the survey and says, "
                         "premise by premise, what it changed in the design")
    plan["literature_ref"] = reference
    return [f"{experiment}: a change of direction, surveyed in {reference}"] + notes


def direction(state: State, literature: str | None, skipped: str | None, same: bool,
              question: str | None = None, position: str | None = None) -> list[str]:
    """Say what literature the direction page rests on, after changing it.

    The page states the research question, the paper position, and which routes are confirmed,
    bounded or dropped. Those are the conclusions a project is most tempted to draw from its own
    results alone, so every change to the page is declared: surveyed, skipped by the user's
    decision, or not a change of direction at all. The document check fails until it is.
    """
    path, front, body = direction_page(state)
    given = [flag for flag, value in (("--literature", literature), ("--literature-skipped", skipped), ("--same-direction", same)) if value]
    if len(given) > 1:
        raise StateError("give one of " + ", ".join(given) + ", not several")
    report = []
    for key, value in (("research_question", question), ("paper_position", position)):
        if value is not None:
            value = " ".join(value.split())
            if not value:
                raise StateError(f"--{'question' if key == 'research_question' else 'position'} needs text")
            if front.get(key) != value:
                report.append(f"DIRECTION.{key}: {shown(front.get(key))} -> {shown(value)}")
                front[key] = value
    core, page = direction_digests(front, body)
    declared = "question_sha256" in front
    if not given:
        if state.profile.get("literature_gate"):
            raise StateError(
                "this project keeps the literature gate, so a change to the direction page says how it stands to it. Give one of:\n"
                + GATE_OPTIONS +
                "  --same-direction                                     the question, task, core hypothesis, method route and paper\n"
                "                                                       position are unchanged; no route was opened, stopped or reopened")
    elif same:
        basis = next((f"{kind} {front[key]}" for kind, key in (("surveyed in", "literature_ref"),
                                                               ("survey skipped by the user's decision in", "literature_skip_ref"))
                      if not unset(front.get(key))), None)
        if not declared or basis is None:
            raise StateError("--same-direction: no literature basis is on record for this page yet, neither a survey nor the user's "
                             "decision to skip one, so there is no earlier direction to continue. Give one of:\n" + GATE_OPTIONS)
        if front["question_sha256"] != core:
            raise StateError("--same-direction: the research question or the paper position changed since the last declaration, "
                             "and that is a change of direction. Give one of:\n" + GATE_OPTIONS)
        report.append(f"DIRECTION: declared as the same direction as before ({basis})")
    elif skipped:
        front.update(literature_ref="none", literature_skip_ref=state.evidence(
            skipped, "--literature-skipped", "save the user's words deciding to skip the survey there first"))
        report.append(f"DIRECTION: a change of direction without a literature survey, by the user's decision in {skipped}")
    else:
        reference, notes = surveyed(state, literature, "DIRECTION")
        front.update(literature_ref=reference, literature_skip_ref="none")
        report += [f"DIRECTION: a change of direction, surveyed in {reference}"] + notes
    for key in ("literature_ref", "literature_skip_ref"):
        front.setdefault(key, "none")
    if (front.get("question_sha256"), front.get("direction_sha256")) == (core, page) and not report:
        return []
    front.update(direction_declared_on=state.today, question_sha256=core, direction_sha256=page, last_updated=state.today)
    state.files[path] = page_text(front, body)
    return report or ["DIRECTION: the page is recorded as it stands"]


def freeze(state: State, experiment: str, decision: str, literature: str | None = None, skipped: str | None = None,
           same_as: str | None = None) -> list[str]:
    plan = state.plan(experiment)
    folder = state.change_dir(plan)
    if plan.get("protocol_frozen") is True:
        raise StateError(f"{experiment}: already frozen. If the protocol has to change, save the user's decision and use amend; "
                         "if an assumption changed, close this plan and register a new one")
    if plan.get("status") not in DESIGN_STATES:
        raise StateError(f"{experiment}: {plan.get('status')} plans are not frozen")
    reference = state.evidence(decision, "--decision", "save the user's words confirming the design there first")
    found = state.registration_problems(plan)
    if found:
        raise StateError(f"{experiment}: the registration does not validate, so it cannot be frozen\n  " + "\n  ".join(found))
    report = literature_gate(state, plan, folder, literature, skipped, same_as)
    digest = protocol_digest(folder)
    plan.update(status="frozen", openspec_validation="passed", design_confirmed=True, protocol_frozen=True,
                protocol_sha256=digest, design_decision_ref=reference)
    return report + [f"{experiment}: frozen (protocol sha256 {digest[:12]}…); execution is "
                     + ("authorized" if plan.get("execution_authorized") is True else "not authorized")]


def frozen_plan(state: State, experiment: str, states: tuple[str, ...]) -> tuple[dict, Path]:
    plan = state.plan(experiment)
    if plan.get("protocol_frozen") is not True or plan.get("design_confirmed") is not True:
        raise StateError(f"{experiment}: the design is confirmed and frozen first (freeze); only then does this apply")
    if plan.get("status") not in states:
        raise StateError(f"{experiment}: {plan.get('status')}; this applies to plans that are {' or '.join(states)}")
    return plan, state.change_dir(plan)


def authorize(state: State, experiment: str, decision: str) -> list[str]:
    plan, folder = frozen_plan(state, experiment, ("frozen", "active"))
    if protocol_digest(folder) != plan.get("protocol_sha256"):
        raise StateError(f"{experiment}: the protocol files differ from the frozen hash; settle that first (amend, or restore the files)")
    plan.update(execution_authorized=True,
                execution_decision_ref=state.evidence(decision, "--decision", "save the user's words authorizing the run there first"))
    return [f"{experiment}: execution authorized by {decision}; the authorization covers what that record states, nothing more"]


def amend(state: State, experiment: str, decision: str) -> list[str]:
    plan, folder = frozen_plan(state, experiment, ("frozen", "active", "completed"))
    old, new = plan.get("protocol_sha256"), protocol_digest(folder)
    if new == old:
        raise StateError(f"{experiment}: the protocol files still match the frozen hash; there is nothing to amend")
    reference = state.evidence(decision, "--decision", "save the user's words approving the change there first")
    found = state.registration_problems(plan)
    if found:
        raise StateError(f"{experiment}: the amended registration does not validate\n  " + "\n  ".join(found))
    plan.update(protocol_sha256=new, prior_protocol_sha256s=[*(plan.get("prior_protocol_sha256s") or []), old],
                amendment_decision_refs=[*(plan.get("amendment_decision_refs") or []), reference])
    earlier = [run.get("run_id") for run in state.runs_of(plan)]
    return [f"{experiment}: protocol amended ({str(old)[:12]}… -> {new[:12]}…) by {decision}"] + (
        [f"runs recorded under an earlier hash keep it and cannot be resumed under the new one: {', '.join(map(str, earlier))}"]
        if earlier else [])


def complete(state: State, experiment: str, findings: str, reproducibility: str, level: str,
             exception: str | None = None) -> list[str]:
    plan = state.plan(experiment)
    if plan.get("status") != "active":
        raise StateError(f"{experiment}: {plan.get('status')}; only a plan whose runs have been made is completed")
    runs = state.runs_of(plan)
    unfinished = [f"{run.get('run_id')} ({run.get('status')})" for run in runs if run.get("status") not in ("completed", "invalid")]
    if not runs or unfinished:
        raise StateError(f"{experiment}: " + ("no run is indexed for it" if not runs else "runs still open: " + ", ".join(unfinished))
                         + "; record how each run ended first (scripts/ops/research_run_support.py checkpoint)")
    minimum = state.profile.get("minimum_reproducibility") if state.profile.get("initialized") else None
    if minimum in LEVELS and LEVELS.index(level) < LEVELS.index(minimum) and not exception:
        raise StateError(f"{experiment}: {level} is below the project's minimum {minimum}; reach it, or save the user's decision to "
                         "accept less and pass it as --exception")
    plan.update(status="completed", findings_path=state.evidence(findings, "--findings", "write the report first"),
                reproducibility_path=state.evidence(reproducibility, "--reproducibility", "write the reproduction record first"),
                reproducibility_level=level)
    if exception:
        plan["reproducibility_exception_ref"] = state.evidence(exception, "--exception", "save the user's words there first")
    return [f"{experiment}: completed at {level}; reconcile claims and direction, then archive it"]


def close(state: State, experiment: str, outcome: str, note: str) -> list[str]:
    plan = state.plan(experiment)
    if plan.get("status") in FINISHED:
        raise StateError(f"{experiment}: already {plan.get('status')}")
    running = [f"{run.get('run_id')} ({run.get('status')})" for run in state.runs_of(plan) if run.get("status") in OPEN_RUNS]
    if running:
        raise StateError(f"{experiment}: runs still open: {', '.join(running)}; record how each ended first")
    if not note.strip():
        raise StateError("--note: say why, and what replaces it if anything does")
    old = plan.get("status")
    plan.update(status=outcome, closed_on=state.today, closure_note=" ".join(note.split()))
    return [f"{experiment}: {old} -> {outcome}"]


def append_records(text: str, key: str, records: list[dict]) -> str:
    """Add records to one of the two YAML lists in ARCHIVE.md without rewriting what is already there."""
    if not records:
        return text
    match = re.search(r"^```yaml[ \t]*\n(" + key + r":.*?)^```[ \t]*$", text, re.M | re.S)
    if not match:
        raise StateError(f"{DOCS}/ARCHIVE.md has no YAML block that starts with '{key}:'; see the document contract")
    block = match.group(1)
    try:
        old = yaml.safe_load(block)[key] or []
    except (yaml.YAMLError, KeyError, TypeError) as exc:
        raise StateError(f"{DOCS}/ARCHIVE.md: cannot read the '{key}' list: {exc}") from None
    items = yaml.safe_dump(records, allow_unicode=True, sort_keys=False, width=4096)
    first = re.search(r"^([ \t]*)- ", block, re.M)
    new = (block.rstrip("\n") + "\n" + textwrap.indent(items, first.group(1))) if first else f"{key}:\n{items}"
    try:
        intact = yaml.safe_load(new)[key] == old + records
    except (yaml.YAMLError, KeyError, TypeError):
        intact = False
    if not intact:  # an unusual layout: rewrite this one list rather than risk a wrong append
        new = yaml.safe_dump({key: old + records}, allow_unicode=True, sort_keys=False, width=4096)
    return text[:match.start(1)] + new + text[match.end(1):]


def mentions(state: State, words: list[str]) -> None:
    """Note the lines of the live pages that still name an archived plan. Runs once the pages are written."""
    pattern = re.compile("|".join(r"(?<![A-Za-z0-9_-])" + re.escape(word) + r"(?![A-Za-z0-9_-])" for word in sorted(set(words))))
    found = []
    for name in ROTATABLE:
        try:
            lines = (state.docs / f"{name}.md").read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        found += [f"{DOCS}/{name}.md:{number}" for number, line in enumerate(lines, 1) if pattern.search(line)]
    if found:
        state.notes.append("the live pages still name what was archived; cut those passages down to a link: "
                           + ", ".join(found[:8]) + (f" and {len(found) - 8} more" if len(found) > 8 else ""))


def archive(state: State, experiments: list[str], finished: bool = False) -> list[str]:
    targets = [plan for plan in state.plans if plan.get("status") in FINISHED] if finished else [state.plan(e) for e in experiments]
    if not targets:
        raise StateError("nothing to archive: " + ("no plan in the live index is completed, superseded or abandoned" if finished
                                                   else "name the plans, or pass --finished"))
    for plan in targets:
        if plan.get("status") not in FINISHED:
            raise StateError(f"{plan.get('experiment_id')}: {plan.get('status')}; only completed, superseded or abandoned plans are "
                             "archived (complete or close it first)")
    path = state.docs / "ARCHIVE.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise StateError(f"{DOCS}/ARCHIVE.md is missing; scripts/ops/research_init.py apply creates it") from None
    moved = [run for plan in targets for run in state.runs_of(plan)]
    state.files[path] = append_records(append_records(text, "experiments", targets), "runs", moved)
    report = [f"{plan.get('experiment_id')}: archived with {len(state.runs_of(plan))} run record(s)" for plan in targets]
    words = [str(plan.get(key)) for plan in targets for key in ("experiment_id", "openspec_change_id") if not unset(plan.get(key))]
    state.front["ACTIVE_PLAN"]["experiments"] = [plan for plan in state.plans if not any(plan is t for t in targets)]
    state.front["PROGRESS"]["runs"] = [run for run in state.runs if not any(run is m for m in moved)]
    state.after.append(lambda: mentions(state, words))
    return report


def focus(state: State, experiment: str) -> list[str]:
    state.plan(experiment)
    state.front["ACTIVE_PLAN"]["primary_experiment"] = experiment
    return []


def set_next(state: State, text: str) -> list[str]:
    text = " ".join(str(text).split())
    if unset(text):
        raise StateError("the next action must be one concrete, verifiable action")
    old = state.front["CURRENT"].get("current_next_action")
    state.front["CURRENT"]["current_next_action"] = text
    return [] if old == text else [f"next action: {shown(text)}"]


def block(state: State, text: str | None) -> list[str]:
    if text is None:
        state.front["CURRENT"]["blocked_by"] = "none"
        return ["blocker cleared"] + (["the primary run is still recorded as blocked: checkpoint it once it can go on"]
                                      if state.front["PROGRESS"].get("status") == "blocked" else [])
    text = " ".join(text.split())
    if unset(text) or AUTO_BLOCK.match(text):
        raise StateError("say what is in the way (a text that does not start with 'run <id>:', which marks a blocker copied from a run)")
    state.front["CURRENT"]["blocked_by"] = text
    return []


def relink(body: str, prefix: str = "../") -> str:
    """Keep relative links working in a copy that sits one folder deeper. Fenced code is left alone."""
    def fix(match: re.Match) -> str:
        target = match.group(2)
        return match.group(0) if re.match(r"(?:[a-z][a-z0-9+.-]*:|/|#|<)", target, re.I) else match.group(1) + prefix + target
    parts = FENCE.split(body)
    return "".join(part if index % 2 else re.sub(r"(\]\()([^)\s]+)", fix, part) for index, part in enumerate(parts))


def rotate(state: State, page: str) -> list[str]:
    name = page.upper()[:-3] if page.upper().endswith(".MD") else page.upper()
    if name not in ROTATABLE:
        raise StateError(f"rotate takes one of: {', '.join(ROTATABLE)}")
    path = state.docs / f"{name}.md"
    if name in PAGES:
        head, body = None, state.body[name]
    else:
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        match = FRONT.match(text)
        if not match:
            raise StateError(f"{path.relative_to(state.root)}: missing YAML frontmatter")
        head, body = text[:match.end()], text[match.end():]
    if not body.strip():
        raise StateError(f"{DOCS}/{name}.md has no body to move")
    zh = state.profile.get("language") != "en"
    stamp, number = state.today.isoformat(), 1
    snapshot = state.docs / "history" / f"{name}-{stamp}.md"
    while snapshot.exists():
        number += 1
        snapshot = state.docs / "history" / f"{name}-{stamp}-{number}.md"
    title = next((line for line in body.splitlines() if line.startswith("# ")), f"# {name}")
    link = f"history/{snapshot.name}"
    if zh:
        intro = (f"# {name}.md 的正文快照（{stamp}）\n\n由 `scripts/ops/research_state.py rotate` 从 [{name}.md](../{name}.md) 移出，"
                 "只供回查，不再更新。\n\n---\n")
        stub = f"\n{title}\n\n此前的正文在 [{link}]({link})。本页只写现在仍然成立的内容；过程和细节留在运行报告、决定记录和归档里，这里放链接。\n"
    else:
        intro = (f"# Body of {name}.md as of {stamp}\n\nMoved out of [{name}.md](../{name}.md) by `scripts/ops/research_state.py rotate`; "
                 "kept for reference, no longer updated.\n\n---\n")
        stub = (f"\n{title}\n\nThe earlier body is in [{link}]({link}). This page holds only what is true now; process and detail stay "
                "in run reports, decision records and the archive, linked from here.\n")
    state.files[snapshot] = intro + relink(body)
    if head is None:
        state.body[name] = stub
    else:
        front = read_page(path)[0]
        if "direction_sha256" in front and direction_digests(front, body)[1] == front["direction_sha256"]:
            # moving old prose aside is not a change of direction: a declaration that held keeps holding
            front["direction_sha256"] = direction_digests(front, stub)[1]
            head = front_text(front)
        state.files[path] = head + stub
    script = state.root / "scripts/gitbook/generate_navigation.py"
    if state.profile.get("navigation") == "gitbook" and script.is_file():  # a new page: the published navigation lists it
        state.also.append(state.root / "docs/SUMMARY.md")
        state.after.append(lambda: subprocess.run([sys.executable, str(script)], cwd=state.root, capture_output=True))
    size = len(body.encode("utf-8")) / 1000
    return [f"{DOCS}/{name}.md: {size:.0f} KB of body moved to {DOCS}/{link}; write what holds now in its place"]


# ------------------------------------------------------------------ command line

def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--root", type=Path, default=ROOT)
    cli.add_argument("--verbose", action="store_true", help="list every derived field that changed, not only the count")
    commands = cli.add_subparsers(dest="action", required=True, metavar="command")

    def command(name: str, text: str, plan: bool = True):
        parser = commands.add_parser(name, help=text)
        if plan:
            parser.add_argument("experiment", help="experiment id in the plan index")
            parser.add_argument("--next", dest="next_action", metavar="TEXT", help="also set the next action")
        return parser

    command("sync", "recompute the derived fields", plan=False).add_argument(
        "--check", action="store_true", help="only report what would change; exit 1 if anything would")
    parser = command("add", "index a plan")
    parser.add_argument("--change", help="its registration under openspec/changes/ (default: the experiment id)")
    parser.add_argument("--draft", metavar="PATH", help="an unregistered draft file instead of a registration")
    parser.add_argument("--status", choices=DESIGN_STATES, help="default: design_only, or draft with --draft")
    parser.add_argument("--primary", action="store_true", help="make it the primary plan")
    parser = command("stage", "move a plan between design states")
    parser.add_argument("status", choices=DESIGN_STATES)
    parser.add_argument("--change", help="the registration a draft now has")
    for name, text in (("freeze", "record the user's design confirmation and the protocol hash"),
                       ("authorize", "record the user's authorization to run"),
                       ("amend", "re-freeze after a protocol change the user approved")):
        parser = command(name, text)
        parser.add_argument("--decision", required=True, metavar="PATH[#anchor]",
                            help="repository file that holds the user's words and date")
        if name == "freeze":
            parser.add_argument("--literature", metavar="SURVEY", help="a new direction: the survey under docs/literature/syntheses/")
            parser.add_argument("--literature-skipped", metavar="PATH[#anchor]",
                                help="a new direction: the user's decision to skip the survey")
            parser.add_argument("--same-direction-as", metavar="ID|DIRECTION",
                                help="not a new direction: the earlier plan it continues, or DIRECTION for the direction page")
    parser = command("complete", "record the report and the reproduction evidence of a plan whose runs have ended")
    parser.add_argument("--findings", required=True, metavar="PATH")
    parser.add_argument("--reproducibility", required=True, metavar="PATH")
    parser.add_argument("--level", required=True, choices=LEVELS)
    parser.add_argument("--exception", metavar="PATH", help="the user's decision to accept less than the project's minimum level")
    parser = command("close", "mark a plan superseded or abandoned")
    parser.add_argument("--as", dest="outcome", required=True, choices=("superseded", "abandoned"))
    parser.add_argument("--note", required=True, help="why, and what replaces it")
    parser = commands.add_parser("archive", help="move finished plans and their runs to ARCHIVE.md")
    parser.add_argument("experiments", nargs="*", metavar="experiment")
    parser.add_argument("--finished", action="store_true", help="every completed, superseded or abandoned plan")
    parser.add_argument("--next", dest="next_action", metavar="TEXT", help="also set the next action")
    command("focus", "make a plan the primary one")
    command("next", "set the one next action", plan=False).add_argument("text")
    command("block", "record what is in the way", plan=False).add_argument("text")
    command("unblock", "clear the recorded blocker", plan=False)
    command("rotate", "move a page's body to a dated snapshot", plan=False).add_argument("page", help=" | ".join(ROTATABLE))
    parser = command("direction", "after changing DIRECTION.md: record what literature the change rests on", plan=False)
    parser.add_argument("--literature", metavar="SURVEY", help="a change of direction: the survey under docs/literature/syntheses/")
    parser.add_argument("--literature-skipped", metavar="PATH[#anchor]", help="a change of direction: the user's decision to skip the survey")
    parser.add_argument("--same-direction", action="store_true",
                        help="not a change of direction: question, task, hypothesis, method route and paper position are unchanged")
    parser.add_argument("--question", metavar="TEXT", help="also set research_question")
    parser.add_argument("--position", metavar="TEXT", help="also set paper_position")
    args = cli.parse_args()
    root = args.root.resolve()

    def action(state: State) -> list[str]:
        e = getattr(args, "experiment", None)
        report = {
            "sync": lambda: [],
            "add": lambda: add(state, e, args.change, args.draft, args.status, args.primary),
            "stage": lambda: stage(state, e, args.status, args.change),
            "freeze": lambda: freeze(state, e, args.decision, args.literature, args.literature_skipped, args.same_direction_as),
            "authorize": lambda: authorize(state, e, args.decision),
            "amend": lambda: amend(state, e, args.decision),
            "complete": lambda: complete(state, e, args.findings, args.reproducibility, args.level, args.exception),
            "close": lambda: close(state, e, args.outcome, args.note),
            "archive": lambda: archive(state, args.experiments, args.finished),
            "focus": lambda: focus(state, e),
            "next": lambda: set_next(state, args.text),
            "block": lambda: block(state, args.text),
            "unblock": lambda: block(state, None),
            "rotate": lambda: rotate(state, args.page),
            "direction": lambda: direction(state, args.literature, args.literature_skipped, args.same_direction,
                                           args.question, args.position),
        }[args.action]()
        if getattr(args, "next_action", None):
            report += set_next(state, args.next_action)
        elif args.action in ("add", "stage", "freeze", "authorize", "amend", "complete", "close", "archive", "focus"):
            report.append(f"next action on record: {shown(state.front['CURRENT'].get('current_next_action'))} "
                          "(if this step changed it: research_state.py next \"...\")")
        return report

    try:
        if args.action == "sync" and args.check:
            pending = derive(State(root).front)
            print("\n".join(pending) if pending else "derived fields: in step")
            return int(bool(pending))
        report, changes, remaining = apply(root, action)
    except StateError as problem:
        print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    report += changes if args.verbose else summarize(changes)
    print("\n".join(report) if report else "nothing to change")
    python = load_profile(root).get("python") or "python3"
    print("documents: OK" if not remaining else
          f"documents: {len(remaining)} earlier problem(s) remain; see {python} scripts/ops/check_research_docs.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
