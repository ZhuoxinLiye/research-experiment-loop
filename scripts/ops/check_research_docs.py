#!/usr/bin/env python3
"""Validate current and historical research records, and navigation when the project publishes one."""
import argparse
from pathlib import Path
from posixpath import dirname, join, normpath
from urllib.parse import unquote
import re
import subprocess
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from research_profile import load_profile  # noqa: E402
from validate_research_loop import load_mapping, records, reference, unset, validate  # noqa: E402

LINK_SOURCES = ("docs/literature/README.md", "docs/research/DIRECTION.md", "docs/research/CLAIMS.md")
FINISHED = ("completed", "superseded", "abandoned")
# How large the prose of a live page may grow before reading it whole stops being useful, in kB of
# UTF-8 (bytes track what an agent has to load more evenly across languages than characters do).
# The index entries in the frontmatter do not count: scripts read those.
BUDGET_KB = {"CURRENT.md": 12, "ACTIVE_PLAN.md": 12, "PROGRESS.md": 12, "DIRECTION.md": 24}


def record_links(text, source):
    # Local Markdown evidence links only; leave raw data and external stores
    # to the on-host validator. Skip fenced examples.
    prose = re.sub(r"^```[^\n]*\n.*?^```[^\n]*$", "", text or "", flags=re.M | re.S)
    targets = set()
    for target in re.findall(r"\]\(([^\s)]+)\)", prose):
        path = unquote(target.split("#", 1)[0])
        if path.endswith(".md") and not re.match(r"^(?:[a-z]+:|/)", path, re.I):
            targets.add(normpath(join(dirname(source), path)))
    return targets


def archive_records(body: str) -> dict:
    """Read the two canonical YAML lists; historical prose may contain examples."""
    archive = {}
    for block in re.findall(r"^```yaml\s*\n(.*?)^```[ \t]*$", body, re.M | re.S):
        if not re.match(r"^(experiments|runs):", block):
            continue
        data = yaml.safe_load(block)
        for key in ("experiments", "runs"):
            if key in data:
                value = data[key]
                if key in archive or not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
                    raise ValueError(f"invalid or duplicate archive list: {key}")
                archive[key] = value
    if archive.keys() != {"experiments", "runs"}:
        raise ValueError("archive needs experiments and runs lists")
    return archive


def check_history(root, archive, progress, plans, errors):
    seen_plans = {p.get("experiment_id") for p in plans}
    for plan in archive["experiments"]:
        eid = plan.get("experiment_id")
        if unset(eid) or eid in seen_plans:
            errors.append(f"duplicate/missing historical experiment ID: {eid}")
        seen_plans.add(eid)
        for key in ("findings_path", "reproducibility_path"):
            if plan.get("status") == "completed" or not unset(plan.get(key)):
                reference(root, plan.get(key), f"ARCHIVE {eid}.{key}", errors)
        if not unset(plan.get("plan_path")):
            path = plan["plan_path"]
            reference(root, path, f"ARCHIVE {eid}.plan_path", errors, directory=not Path(path).suffix)
    seen_runs = {r.get("run_id") for r in records(progress.get("runs"), "PROGRESS.runs", errors)}
    historical = records(progress.get("historical_runs", []), "PROGRESS.historical_runs", errors)
    for record in archive["runs"] + historical:
        rid = record.get("run_id")
        if unset(rid) or rid in seen_runs:
            errors.append(f"duplicate/missing historical run ID: {rid}")
        seen_runs.add(rid)
        path = reference(root, record.get("manifest_path"), f"history {rid}.manifest_path", errors)
        if path:
            manifest = load_mapping(path, errors, frontmatter=False)
            for key in ("run_id", "openspec_change_id", "status"):
                if manifest.get(key) != record.get(key):
                    errors.append(f"history {rid}: {key} differs from manifest")


def housekeeping(root):
    """What keeps the live pages short: finished plans moved to the archive, prose within budget.

    Returns facts, not sentences, so each caller words them for its reader. Never an error: a plan
    may wait in the live index for its claims to be reconciled, and a budget is a reminder.
    """
    docs, items, scratch = Path(root) / "docs/research", [], []
    plans = load_mapping(docs / "ACTIVE_PLAN.md", scratch).get("experiments")
    done = [str(plan.get("experiment_id")) for plan in plans if isinstance(plan, dict) and plan.get("status") in FINISHED] \
        if isinstance(plans, list) else []
    if done:
        items.append({"kind": "finished", "ids": done})
    for name, budget in BUDGET_KB.items():
        try:
            text = (docs / name).read_text(encoding="utf-8")
        except OSError:
            continue
        front = re.match(r"\A---\r?\n.*?\r?\n---(?:\r?\n|$)", text, re.S)
        size = len(text[front.end() if front else 0:].encode("utf-8")) / 1000
        if size > budget:
            items.append({"kind": "long", "page": name, "kb": round(size), "budget": budget})
    return items


def housekeeping_notes(root):
    notes = []
    for item in housekeeping(root):
        if item["kind"] == "finished":
            ids = item["ids"]
            notes.append(f"{len(ids)} finished plan(s) are still in the live index ({', '.join(ids[:5])}"
                         + (f" and {len(ids) - 5} more" if len(ids) > 5 else "") + "); once claims and direction are reconciled, "
                         "move them out with scripts/ops/research_state.py archive")
        else:
            notes.append(f"docs/research/{item['page']}: {item['kb']} kB of prose (budget {item['budget']} kB); move the old text aside "
                         f"with scripts/ops/research_state.py rotate {item['page'][:-3]}, then write only what holds now")
    return notes


def check(root, *, handoff=False, check_openspec=True, registration=None):
    """Return (errors, notes, navigation_checked)."""
    root = root.resolve()
    errors, notes = validate(root, handoff=handoff, check_openspec=check_openspec, registration=registration)
    docs = root / "docs/research"
    scratch = []  # problems in these three owners were already reported by validate()
    current, progress, plans = (load_mapping(docs / (name + ".md"), scratch) for name in ("CURRENT", "PROGRESS", "ACTIVE_PLAN"))
    if progress.get("status") == "blocked" and current.get("status") != "blocked":
        errors.append("CURRENT: primary run is blocked; update current status and blocked_by")
    try:
        archive = archive_records((docs / "ARCHIVE.md").read_text(encoding="utf-8"))
        check_history(root, archive, progress,
                      records(plans.get("experiments"), "ACTIVE_PLAN.experiments", scratch), errors)
    except OSError:
        errors.append("ARCHIVE.md: missing; it holds the plans and runs moved out of the live indexes")
    except (ValueError, yaml.YAMLError) as exc:
        errors.append(f"ARCHIVE.md: {exc}")
    for source in LINK_SOURCES:
        path = root / source
        if not path.is_file():
            continue  # required owners are reported by validate(); the literature index is optional
        for target in sorted(record_links(path.read_text(encoding="utf-8"), source)):
            if not (root / target).is_file():
                errors.append(f"{source}: missing evidence link {target}")
    try:
        navigation = load_profile(root).get("navigation") == "gitbook"
    except (OSError, ValueError, yaml.YAMLError):
        navigation = False  # the profile error itself is reported by validate()
    if navigation:
        script = root / "scripts/gitbook/generate_navigation.py"
        if not script.is_file():
            errors.append("navigation: PROFILE.md enables GitBook but scripts/gitbook/generate_navigation.py is missing")
        else:
            nav = subprocess.run([sys.executable, str(script), "--check"], cwd=root, capture_output=True, text=True)
            if nav.returncode:
                errors.append("navigation: " + (nav.stdout or nav.stderr).strip())
    notes += housekeeping_notes(root)
    return errors, notes, navigation


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    cli.add_argument("--handoff", action="store_true", help="also run checkout tracking checks")
    args = cli.parse_args()
    errors, notes, navigation = check(args.root, handoff=args.handoff)
    for note in notes:
        print("NOTE:", note)
    for error in errors:
        print("ERROR:", error)
    if not errors:
        print("research documents and history: OK" + ("; navigation: OK" if navigation else ""))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
