#!/usr/bin/env python3
"""Check the staged Git snapshot for lost research records and stale checkpoint summaries.

With --documents (what the pre-commit hook passes) a commit that touches research state must also
leave the working tree passing the document check, so results cannot be committed unchecked by any
agent or by hand. `git commit --no-verify` remains the way to commit in an emergency.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_research_docs import archive_records, check, record_links  # noqa: E402
from validate_research_loop import unset  # noqa: E402

DOCS = "docs/research/"


def git(*args, check=True):
    return subprocess.run(["git", *args], capture_output=True, check=check)


def contents(revision, path):
    obj = git("show", f"{revision}:{path}", check=False)
    if obj.returncode:
        return None
    return obj.stdout.decode("utf-8")


def inventory(revision):
    def page(name, archive=False):
        text = contents(revision, DOCS + name + ".md")
        if text is None:
            return {}
        if archive:
            return archive_records(text)
        match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", text, re.S)
        if not match:
            raise ValueError(f"{name}.md: missing frontmatter")
        data = yaml.safe_load(match[1])
        if not isinstance(data, dict):
            raise ValueError(f"{name}.md: invalid frontmatter")
        return data

    a = page("ARCHIVE", archive=True)
    progress = page("PROGRESS")
    plans = page("ACTIVE_PLAN")
    result = {}
    for key, rows in (
        ("run_id", progress.get("runs", []) + progress.get("historical_runs", []) + a.get("runs", [])),
        ("experiment_id", plans.get("experiments", []) + a.get("experiments", [])),
    ):
        for row in rows:
            identity = (key, row[key])
            if identity in result:
                raise ValueError(f"duplicate {identity}")
            result[identity] = row
    return result, page("CURRENT"), progress


def checkpoint(text, path):
    if text is None:
        return {}
    data = json.loads(text) if path.endswith(".json") else yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: invalid manifest")
    return data


def check_links(changed, tracked, has_head, errors):
    removed = {p for p in changed - tracked if p.endswith(".md")}
    for path in sorted(tracked):
        if not path.endswith(".md") or not path.startswith(("docs/research/", "docs/adr/", "docs/handoffs/",
                                                           "docs/literature/README", "openspec/changes/")):
            continue
        if not removed and path not in changed:
            continue
        targets = record_links(contents("", path), path)
        broken = targets & removed
        if path in changed:
            old = record_links(contents("HEAD", path), path) if has_head else set()
            broken |= targets - old - tracked
        for target in sorted(broken):
            errors.append(f"{path}: staged evidence link missing {target}")


def validate_staged():
    delta = git("diff", "--cached", "--no-renames", "--name-only", "-z").stdout.decode().split("\0")
    changed = {p for p in delta if p.startswith(("docs/", "openspec/", "experiment_logs/"))}
    if not changed:
        return []
    tracked = set(git("ls-files", "-z").stdout.decode().split("\0"))
    has_head = git("rev-parse", "--verify", "HEAD", check=False).returncode == 0
    before, _, _ = inventory("HEAD") if has_head else ({}, {}, {})
    after, current, progress = inventory("")
    errors = []
    for path in sorted(changed):
        if path in {DOCS + name + ".md" for name in ("CURRENT", "ACTIVE_PLAN", "PROGRESS", "ARCHIVE", "CLAIMS", "DIRECTION")} and path not in tracked:
            errors.append(f"missing staged owner: {path}")
    for key, rid in sorted(before.keys() - after.keys()):
        errors.append(f"{rid}: {key} disappeared; retain its record in the live or historical index")
    log_index = "experiment_logs/experiment.md"
    if log_index in changed and has_head:
        markers = r"^<!-- exp-entry:(.*?) -->$"
        previous_entries = set(re.findall(markers, contents("HEAD", log_index) or "", re.M))
        staged_entries = set(re.findall(markers, contents("", log_index) or "", re.M))
        for missing in sorted(previous_entries - staged_entries):
            errors.append(f"experiment.md: historical entry disappeared: {missing}")
    check_links(changed, tracked, has_head, errors)
    indexed_manifests = set()
    for identity, row in after.items():
        key, rid = identity
        old = before.get(identity, {})
        if key == "experiment_id":
            for field in ("findings_path", "reproducibility_path"):
                path = row.get(field)
                if unset(path):
                    if row.get("status") == "completed" and old != row:
                        errors.append(f"{rid}: missing {field}")
                elif path in changed or old.get(field) != path:
                    # Raw reproduction artifacts can live only on the compute host.
                    if (path.endswith(".md") or path in changed) and path not in tracked:
                        errors.append(f"{rid}: stage referenced {field} {path}")
            continue
        path = row.get("manifest_path")
        if not isinstance(path, str) or unset(path):
            errors.append(f"{rid}: missing manifest_path")
            continue
        indexed_manifests.add(path)
        if path not in changed and old == row:
            continue
        m = checkpoint(contents("", path), path)
        if not m:
            errors.append(f"{rid}: missing staged manifest {path}")
            continue
        for field in ("status", "run_id", "openspec_change_id"):
            if m.get(field) != row.get(field):
                errors.append(f"{rid}: staged {field} differs from manifest")
        previous = checkpoint(contents("HEAD", path), path) if has_head else {}
        for field in ("last_verified_progress", "next_action"):
            # Preserve independently worded summaries. If the fact changes, either
            # use the source value or stage its updated human-readable summary.
            if (m.get(field) and m[field] != previous.get(field) and
                    row.get(field) != m[field] and (not row.get(field) or row.get(field) == old.get(field))):
                errors.append(f"{rid}: update {field} in the run index with this checkpoint")
    for path in changed - indexed_manifests:
        parts = Path(path).parts
        if (len(parts) == 3 and parts[0] == "experiment_logs" and
                parts[2] in ("manifest.json", "manifest.yaml", "manifest.yml") and path in tracked):
            data = checkpoint(contents("", path), path)
            if not unset(data.get("openspec_change_id")) and not unset(data.get("run_id")):
                errors.append(f"{path}: registered run missing from the current or historical index")
    active = progress.get("active_run")
    if not unset(active) and (changed & {DOCS + name + ".md" for name in ("CURRENT", "ACTIVE_PLAN", "PROGRESS")} or
                              after.get(("run_id", active), {}).get("manifest_path") in changed):
        run = after.get(("run_id", active), {})
        if (run.get("status") != progress.get("status") or run.get("openspec_change_id") != current.get("active_change")
                or (run.get("status") == "blocked" and (current.get("status") != "blocked" or unset(current.get("blocked_by"))))):
            errors.append("primary status/blocker differs between CURRENT and staged run")
    return errors


def touches_state():
    """Whether the staged change includes a state page, a registration or a run manifest."""
    staged = git("diff", "--cached", "--no-renames", "--name-only", "-z").stdout.decode().split("\0")
    return any(path.startswith((DOCS, "openspec/changes/")) or
               (path.startswith("experiment_logs/") and Path(path).name.startswith("manifest.")) for path in staged)


def main():
    try:
        errors = validate_staged()
        if "--documents" in sys.argv[1:] and touches_state():
            # The working tree, not the staged snapshot: referenced results often live outside Git.
            errors += [f"documents: {error}" for error in check(Path.cwd(), check_openspec=False)[0]]
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError, yaml.YAMLError) as exc:
        errors = [str(exc)]
    for error in errors:
        print(f"research commit: {error}", file=sys.stderr)
    if any(error.startswith("documents: ") for error in errors):
        print("research commit: fix these (scripts/ops/research_state.py sync repairs the derived fields), "
              "then commit again", file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
