#!/usr/bin/env python3
"""Validate research state references and transitions; never run experiments.

Requires PyYAML and the repository's OpenSpec CLI. Semantic/scientific review
still requires reading the linked evidence. --handoff also checks Git tracking.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml


SKILLS = ("loop", "plan", "register", "run", "review", "reconcile")
WORKFLOW_FILES = (
    ".agents/skills/research-grill/SKILL.md",
    ".agents/skills/handoff/SKILL.md",
    ".agents/skills/handoff/references/packet-template.md",
    *(
        f".agents/skills/research-experiment-loop/references/{name}.md"
        for name in ("document-contracts", "state-machine", "openspec-contract",
                     "execution-and-reproducibility", "result-brief-template",
                     "scenario-matrix", "history-audit")
    ),
    ".claude/skills/grill-with-docs/SKILL.md",
    ".claude/skills/grilling/SKILL.md",
    ".claude/skills/domain-modeling/SKILL.md",
    ".claude/skills/domain-modeling/ADR-FORMAT.md",
    ".claude/skills/domain-modeling/CONTEXT-FORMAT.md",
)
DOC_KEYS = {
    "CURRENT.md": {"status", "last_updated", "active_change", "active_changes", "current_plan", "current_next_action", "blocked_by"},
    "DIRECTION.md": {"status", "last_updated", "research_question", "paper_position"},
    "ACTIVE_PLAN.md": {"status", "last_updated", "primary_experiment", "active_experiment_count", "experiments"},
    "PROGRESS.md": {"status", "last_updated", "active_run", "active_change", "active_changes", "runs"},
    "CLAIMS.md": {"last_updated"},
}
PLAN_RUN_STATES = {
    "draft": {"not_started"},
    "grilling": {"not_started"},
    "design_only": {"not_started"},
    "awaiting_user": {"not_started"},
    "openspec_proposed": {"not_started"},
    "openspec_validated": {"not_started"},
    "frozen": {"not_started", "preflight", "blocked"},
    "active": {"preflight", "running", "checkpointed", "interrupted", "blocked", "completed", "invalid"},
    "completed": {"completed", "invalid"},
    "superseded": {"completed", "invalid", "interrupted", "not_started"},
    "abandoned": {"completed", "invalid", "interrupted", "not_started"},
}
CURRENT_STATES = {
    "draft": "planning", "grilling": "planning",
    "design_only": "planning", "awaiting_user": "planning",
    "openspec_proposed": "planning", "openspec_validated": "planning",
    "frozen": "frozen", "active": "running", "completed": "reviewing",
    "superseded": "reviewing", "abandoned": "reviewing",
}
UNSET = {"", "none", "unknown", "not_started", "not_recomputed"}


def unset(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() in UNSET)


def load_mapping(path: Path, errors: list[str], frontmatter: bool = True) -> dict:
    try:
        body = path.read_text(encoding="utf-8")
        if frontmatter:
            match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", body, re.S)
            if not match:
                raise ValueError("missing YAML frontmatter")
            body = match.group(1)
        result = json.loads(body) if path.suffix == ".json" else yaml.safe_load(body)
        if not isinstance(result, dict):
            raise ValueError("expected a mapping")
        return result
    except (OSError, ValueError, yaml.YAMLError) as exc:
        errors.append(f"{path}: {exc}")
        return {}


def reference(root: Path, value: object, label: str, errors: list[str], directory: bool = False) -> Path | None:
    if not isinstance(value, str) or unset(value):
        errors.append(f"{label}: missing evidence path")
        return None
    path = (root / value.split("#", 1)[0]).resolve()
    if not path.is_relative_to(root):
        errors.append(f"{label}: use a repository-relative, transferable path")
        return None
    if not (path.is_dir() if directory else path.is_file()):
        errors.append(f"{label}: missing {'directory' if directory else 'file'} {value}")
        return None
    if not directory and path.stat().st_size == 0:
        errors.append(f"{label}: empty evidence file {value}")
    return path


def records(value: object, label: str, errors: list[str]) -> list[dict]:
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        errors.append(f"{label}: expected a list of mappings")
        return []
    return value


def protocol_digest(change_dir: Path) -> str:
    """Freeze scientific intent and requirements; tasks and results remain mutable."""
    digest = hashlib.sha256()
    paths = [change_dir / "proposal.md", change_dir / "design.md", *sorted((change_dir / "specs").rglob("*.md"))]
    for path in paths:
        digest.update(path.relative_to(change_dir).as_posix().encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def validate(root: Path, *, check_openspec: bool = True, handoff: bool = False) -> tuple[list[str], list[str]]:
    root = root.resolve()
    errors: list[str] = []
    warnings: list[str] = []
    checked_paths: set[Path] = set()
    docs = {}
    for name, keys in DOC_KEYS.items():
        path = root / "docs/research" / name
        checked_paths.add(path)
        docs[name] = load_mapping(path, errors)
        missing = keys - docs[name].keys()
        if missing:
            errors.append(f"{name}: missing fields {', '.join(sorted(missing))}")
    for suffix in SKILLS:
        name = f"research-experiment-{suffix}"
        path = root / ".agents/skills" / name / "SKILL.md"
        checked_paths.add(path)
        data = load_mapping(path, errors)
        if data.get("name") != name or not data.get("description"):
            errors.append(f"{name}: invalid skill identity")
    for value in WORKFLOW_FILES:
        path = reference(root, value, "workflow dependency", errors)
        if path:
            checked_paths.add(path)

    current, index, progress = (docs[name] for name in ("CURRENT.md", "ACTIVE_PLAN.md", "PROGRESS.md"))
    plans = records(index.get("experiments"), "ACTIVE_PLAN.experiments", errors)
    runs = records(progress.get("runs"), "PROGRESS.runs", errors)
    if index.get("active_experiment_count") != len(plans):
        errors.append("ACTIVE_PLAN: active_experiment_count differs from experiments length")
    if unset(current.get("current_next_action")):
        errors.append("CURRENT: current_next_action must describe a concrete action")

    by_change: dict[str, dict] = {}
    by_experiment: dict[str, dict] = {}
    for plan in plans:
        experiment_id = plan.get("experiment_id")
        change_id = plan.get("openspec_change_id")
        status = plan.get("status")
        if not isinstance(experiment_id, str) or unset(experiment_id):
            errors.append("plan: missing experiment_id")
            continue
        if experiment_id in by_experiment:
            errors.append(f"duplicate experiment_id: {experiment_id}")
        by_experiment[experiment_id] = plan
        if status in {"draft", "grilling"} and unset(change_id):
            if plan.get("execution_authorized") is not False:
                errors.append(f"{experiment_id}: unregistered draft cannot authorize execution")
            draft_path = reference(root, plan.get("plan_path"), f"{experiment_id}.draft_path", errors)
            if draft_path:
                checked_paths.add(draft_path)
            continue
        if not isinstance(change_id, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", change_id):
            errors.append(f"{experiment_id}: missing/invalid OpenSpec change ID")
            continue
        if change_id in by_change:
            errors.append(f"duplicate OpenSpec owner: {change_id}")
        by_change[change_id] = plan
        if status not in PLAN_RUN_STATES:
            errors.append(f"{experiment_id}: invalid plan status {status}")
        authorized = plan.get("execution_authorized")
        if not isinstance(authorized, bool):
            errors.append(f"{experiment_id}: execution_authorized must be a boolean")
        if status in {"active", "completed"} and authorized is not True:
            errors.append(f"{experiment_id}: {status} without execution authorization")
        if status == "design_only" and authorized is not False:
            errors.append(f"{experiment_id}: design_only must retain execution_authorized: false")

        change_dir = reference(root, plan.get("plan_path"), f"{experiment_id}.plan_path", errors, directory=True)
        if change_dir is not None:
            expected = root / "openspec/changes" / change_id
            if change_dir != expected:
                errors.append(f"{experiment_id}: plan_path does not resolve to its change ID")
            checked_paths.update(change_dir.rglob("*.md"))
            checked_paths.update(change_dir.glob("*.yaml"))
            if status not in {"openspec_proposed", "awaiting_user"}:
                for name in ("proposal.md", "design.md", "tasks.md"):
                    reference(root, str((change_dir / name).relative_to(root)), f"{change_id}.{name}", errors)
                if not list((change_dir / "specs").glob("*/spec.md")):
                    errors.append(f"{change_id}: missing spec delta")
                if check_openspec:
                    env = {**os.environ, "OPENSPEC_TELEMETRY": "0"}
                    try:
                        command = subprocess.run(
                            ["openspec", "validate", change_id, "--type", "change", "--strict", "--no-interactive"],
                            cwd=root, env=env, capture_output=True, text=True, timeout=30,
                        )
                        if command.returncode:
                            errors.append(f"{change_id}: OpenSpec validation failed: {(command.stderr or command.stdout).strip()}")
                    except (OSError, subprocess.TimeoutExpired) as exc:
                        errors.append(f"{change_id}: cannot validate OpenSpec: {exc}")
            if status in {"frozen", "active", "completed"}:
                if plan.get("design_confirmed") is not True or plan.get("protocol_frozen") is not True:
                    errors.append(f"{experiment_id}: {status} lacks design confirmation/protocol freeze")
                decision = reference(root, plan.get("design_decision_ref"), f"{experiment_id}.design_decision_ref", errors)
                if decision:
                    checked_paths.add(decision)
                try:
                    if plan.get("protocol_sha256") != protocol_digest(change_dir):
                        errors.append(f"{experiment_id}: frozen protocol hash mismatch")
                except OSError as exc:
                    errors.append(f"{experiment_id}: cannot hash protocol: {exc}")
        if authorized is True:
            decision = reference(root, plan.get("execution_decision_ref"), f"{experiment_id}.execution_decision_ref", errors)
            if decision:
                checked_paths.add(decision)
        if status == "completed":
            for key in ("findings_path", "reproducibility_path"):
                path = reference(root, plan.get(key), f"{experiment_id}.{key}", errors)
                if path:
                    checked_paths.add(path)
            if plan.get("reproducibility_level") not in {"R0", "R1", "R2", "R3"}:
                errors.append(f"{experiment_id}: completed plan lacks a reproducibility level")

    if plans:
        primary = by_experiment.get(index.get("primary_experiment"))
        if primary is None:
            errors.append("ACTIVE_PLAN: primary_experiment must identify an indexed experiment")
        else:
            primary_change = primary.get("openspec_change_id")
            if index.get("status") != primary.get("status"):
                errors.append("ACTIVE_PLAN: summary status differs from primary experiment")
            if current.get("active_change") != primary_change or progress.get("active_change") != primary_change:
                errors.append("CURRENT/PROGRESS: primary change differs from ACTIVE_PLAN")
            expected_status = CURRENT_STATES.get(primary.get("status"))
            if current.get("status") not in {expected_status, "blocked"}:
                errors.append("CURRENT: status conflicts with primary plan status")
        path = reference(root, current.get("current_plan"), "CURRENT.current_plan", errors)
        if path and path != root / "docs/research/ACTIVE_PLAN.md":
            errors.append("CURRENT.current_plan must point to the canonical ACTIVE_PLAN index")
    else:
        if index.get("status") != "no_active_plan" or current.get("status") != "no_active_plan":
            errors.append("empty plan index must have no_active_plan state")
        for value in (index.get("primary_experiment"), current.get("current_plan"), current.get("active_change"), progress.get("active_change")):
            if not unset(value):
                errors.append("no_active_plan conflicts with an active reference")
    for name, data in (("CURRENT", current), ("PROGRESS", progress)):
        changes = data.get("active_changes")
        if not isinstance(changes, list) or any(not isinstance(item, str) for item in changes):
            errors.append(f"{name}.active_changes must be a list")
        elif len(changes) != len(set(changes)) or set(changes) != set(by_change):
            errors.append(f"{name}.active_changes differs from the plan index")
    if current.get("status") == "blocked" and unset(current.get("blocked_by")):
        errors.append("CURRENT: blocked state lacks blocked_by")

    run_ids: set[str] = set()
    artifact_paths: set[str] = set()
    run_by_id = {}
    for run in runs:
        run_id = run.get("run_id")
        if not isinstance(run_id, str) or unset(run_id) or run_id in run_ids:
            errors.append(f"invalid/duplicate run_id: {run_id}")
            continue
        run_ids.add(run_id)
        run_by_id[run_id] = run
        change_id = run.get("openspec_change_id")
        plan = by_change.get(change_id)
        if plan is None:
            errors.append(f"{run_id}: run references an unindexed change")
        elif run.get("status") not in PLAN_RUN_STATES.get(plan.get("status"), set()):
            errors.append(f"{run_id}: run status conflicts with plan state")
        if plan is not None and plan.get("execution_authorized") is not True:
            errors.append(f"{run_id}: starting a run requires execution authorization")
        path = reference(root, run.get("manifest_path"), f"{run_id}.manifest_path", errors)
        if not path:
            continue
        checked_paths.add(path)
        manifest = load_mapping(path, errors, frontmatter=False)
        for key in ("run_id", "openspec_change_id", "status"):
            if manifest.get(key) != run.get(key):
                errors.append(f"{run_id}: manifest {key} differs from run index")
        if plan and manifest.get("experiment_id") != plan.get("experiment_id"):
            errors.append(f"{run_id}: manifest experiment_id differs from plan")
        if plan and manifest.get("protocol_sha256") != plan.get("protocol_sha256"):
            errors.append(f"{run_id}: manifest protocol hash differs from frozen plan")
        identity = {"git_commit", "branch", "git_dirty", "config_hash", "data_revision", "env_lock", "server_id", "gpu_info", "seed", "command", "cwd", "log_path", "artifact_path"}
        for key in identity:
            if key not in manifest or unset(manifest.get(key)):
                errors.append(f"{run_id}: missing run identity field {key}")
        if run.get("status") == "running" and unset(manifest.get("pid")):
            errors.append(f"{run_id}: running without PID")
        if run.get("status") == "running" and unset(manifest.get("started_at")):
            errors.append(f"{run_id}: running without process start time")
        if run.get("status") in {"checkpointed", "interrupted", "blocked"} and unset(run.get("next_action")):
            errors.append(f"{run_id}: interrupted/blocked run lacks a recovery action")
        if not isinstance(manifest.get("git_dirty"), bool):
            errors.append(f"{run_id}: git_dirty must be a boolean")
        if manifest.get("git_dirty") is True:
            snapshot = reference(root, manifest.get("code_snapshot_path"), f"{run_id}.code_snapshot_path", errors)
            if snapshot:
                checked_paths.add(snapshot)
                digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
                if manifest.get("code_snapshot_sha256") != digest:
                    errors.append(f"{run_id}: dirty code snapshot hash mismatch")
        output = manifest.get("artifact_path")
        if isinstance(output, str):
            resolved_output = str((root / output).resolve())
            if resolved_output in artifact_paths:
                errors.append(f"{run_id}: output directory shared with another run")
            artifact_paths.add(resolved_output)
    active_run = progress.get("active_run")
    if unset(active_run):
        primary_runs = [run for run in runs if run.get("openspec_change_id") == progress.get("active_change")]
        if progress.get("status") != "not_started" or primary_runs:
            errors.append("PROGRESS: absent active_run conflicts with run records/status")
    elif active_run not in run_by_id:
        errors.append("PROGRESS: active_run has no indexed run/manifest")
    else:
        selected = run_by_id[active_run]
        if progress.get("status") != selected.get("status") or progress.get("active_change") != selected.get("openspec_change_id"):
            errors.append("PROGRESS: primary run differs from summary status/change")
    for change_id, plan in by_change.items():
        if plan.get("status") in {"active", "completed"} and not any(run.get("openspec_change_id") == change_id for run in runs):
            errors.append(f"{change_id}: {plan.get('status')} plan has no run record")

    if handoff:
        navigation = root / "scripts/gitbook/generate_navigation.py"
        for value in ("AGENTS.md", "scripts/ops/validate_research_loop.py",
                      "scripts/gitbook/generate_navigation.py", "docs/SUMMARY.md"):
            path = reference(root, value, "handoff dependency", errors)
            if path:
                checked_paths.add(path)
        if navigation.is_file():
            result = subprocess.run([sys.executable, str(navigation), "--space", "docs", "--check"], cwd=root, capture_output=True, text=True)
            if result.returncode:
                errors.append(f"handoff: stale GitBook navigation: {result.stdout.strip()}")
        for path in sorted(checked_paths):
            if path.is_file():
                result = subprocess.run(["git", "ls-files", "--error-unmatch", "--", str(path.relative_to(root))], cwd=root, capture_output=True)
                if result.returncode:
                    errors.append(f"handoff: untracked evidence {path.relative_to(root)}")
    warnings.append("This check verifies document contracts; it does not prove scientific validity or replay results.")
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--handoff", action="store_true", help="also require the referenced files to be tracked by Git")
    parser.add_argument("--require-openspec", action="store_true", help="require OpenSpec even when no plans are indexed")
    args = parser.parse_args()
    errors, warnings = validate(args.root, handoff=args.handoff)
    if args.require_openspec and not (args.root / "openspec").is_dir():
        errors.append("OpenSpec is not initialized")
    for message in warnings:
        print(f"NOTE: {message}")
    for message in errors:
        print(f"ERROR: {message}")
    if not errors:
        print("research document consistency: OK")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
