#!/usr/bin/env python3
"""Install or upgrade the research skills in a project.

  python3 install.py --target /path/to/project            install or upgrade
  python3 install.py --target /path/to/project --dry-run  show what would change
  python3 install.py --target /path/to/project --status   compare the project with what was installed

Copies the skills (.agents/skills) and their scripts (scripts/ops, scripts/hooks,
scripts/literature, scripts/gitbook) and links each skill into .claude/skills so
that Claude Code and Codex read the same files. Standard library only.

It never overwrites a file it did not install or that was edited since. Your
edits stay; when the suite's version of such a file has changed too, the new
version is written next to yours as <file>.suite-new for you to merge. Deleting
that file tells the next run you have dealt with it. It writes no research
document and changes no Git setting; project decisions are made afterwards with
the research-init skill.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

SUITE = Path(__file__).resolve().parent
PAYLOAD = (".agents/skills", "scripts/ops", "scripts/hooks", "scripts/literature", "scripts/gitbook")
MANIFEST = ".research-loop/installed.json"
RELEASES = "release-hashes.json"  # what each release before the installer shipped, by file
SKIP_PARTS = {"__pycache__", ".pytest_cache"}
SKIP_SUFFIXES = (".pyc", ".suite-new", ".tmp")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def payload_files() -> list[str]:
    files = []
    for folder in PAYLOAD:
        for path in sorted((SUITE / folder).rglob("*")):
            if path.is_file() and not SKIP_PARTS & set(path.parts) and not path.name.endswith(SKIP_SUFFIXES):
                files.append(path.relative_to(SUITE).as_posix())
    return files


def skill_names() -> list[str]:
    return sorted(p.name for p in (SUITE / ".agents/skills").iterdir() if (p / "SKILL.md").is_file())


def released_hashes() -> dict[str, set[str]]:
    """Hashes of the files that releases copied by hand shipped, so an untouched old copy can be upgraded in place."""
    path = SUITE / RELEASES
    if not path.is_file():
        return {}
    known: dict[str, set[str]] = {}
    for files in json.loads(path.read_text(encoding="utf-8")).values():
        for relative, digest in files.items():
            known.setdefault(relative, set()).add(digest)
    return known


def read_manifest(target: Path) -> dict:
    path = target / MANIFEST
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise SystemExit(f"error: {path} is not valid JSON; fix or remove it, then run again")
    return data if isinstance(data, dict) else {}


def copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    shutil.copymode(source, destination)


def install_files(target: Path, recorded: dict, offered: dict, dry_run: bool) -> tuple[dict, dict, list[str], int]:
    """Copy the payload.

    ``recorded`` maps each file a previous run wrote to the hash it wrote. ``offered`` maps each file
    whose suite version was put next to the user's as <file>.suite-new to the hash that was offered.
    Returns both maps as they stand after this run, the report lines and the number of conflicts.
    """
    record, offers, report, conflicts = {}, {}, [], 0
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    released = released_hashes()
    for relative in payload_files():
        source, destination = SUITE / relative, target / relative
        new = sha(source)
        if not destination.exists():
            action = "created"
        else:
            if not destination.is_file():
                report.append(f"conflict  {relative}: a directory or special file is in the way; nothing written")
                conflicts += 1
                continue
            current = sha(destination)
            if current == new:
                action = "unchanged"
            elif recorded.get(relative) == current or current in released.get(relative, ()):
                action = "updated"  # still exactly what a previous install wrote, or what an earlier release shipped
            elif recorded.get(relative) == new:
                # Edited locally while the suite's version stayed the same: nothing to merge.
                report.append(f"kept      {relative}: your edits (the suite's version has not changed)")
                record[relative] = new
                counts["unchanged"] += 1
                continue
            else:
                side = destination.with_name(destination.name + ".suite-new")
                if relative in recorded:
                    record[relative] = recorded[relative]  # keep tracking the version the edits started from
                offers[relative] = new
                if offered.get(relative) == new and not side.exists():
                    # This version was offered before and the side file is gone: the user merged it or
                    # decided to keep theirs. Nothing to ask again until the suite's version changes.
                    report.append(f"kept      {relative}: your version (the suite's version was offered before and you dealt with it)")
                    counts["unchanged"] += 1
                    continue
                if not dry_run:
                    copy_file(source, side)
                why = "edited since it was installed" if relative in recorded else "was not installed by this suite"
                report.append(f"conflict  {relative}: {why}; yours is kept, the suite's version is in {side.name}")
                conflicts += 1
                continue
        if action != "unchanged" and not dry_run:
            copy_file(source, destination)
        counts[action] += 1
        record[relative] = new
        if action != "unchanged":
            report.append(f"{action:<9} {relative}")
    for relative in sorted(set(recorded) - set(payload_files())):
        if (target / relative).is_file():
            report.append(f"obsolete  {relative}: no longer part of the suite; remove it when you no longer need it")
            record[relative] = recorded[relative]
    report.append(f"files: {counts['created']} created, {counts['updated']} updated, {counts['unchanged']} unchanged, {conflicts} conflicts")
    return record, offers, report, conflicts


def link_skills(target: Path, mode: str, dry_run: bool) -> list[str]:
    """Expose every skill under .claude/skills. Something already there that is not ours is left alone."""
    if mode == "none":
        return []
    report = []
    folder = target / ".claude/skills"
    for name in skill_names():
        link = folder / name
        wanted = Path("../../.agents/skills") / name
        if link.is_symlink():
            if Path(os.readlink(link)) == wanted:
                continue
            report.append(f"conflict  .claude/skills/{name}: a link to {os.readlink(link)}; left as it is")
            continue
        if link.exists():
            if mode == "copy" and (link / "SKILL.md").is_file() and sha(link / "SKILL.md") == sha(SUITE / ".agents/skills" / name / "SKILL.md"):
                continue
            report.append(f"conflict  .claude/skills/{name}: exists and is not a link to .agents/skills/{name}; left as it is "
                          "(Claude Code keeps reading it: remove or rename it and run install.py again to use the suite's version)")
            continue
        if dry_run:
            report.append(f"would {'copy' if mode == 'copy' else 'link'} .claude/skills/{name}")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        if mode == "link":
            try:
                os.symlink(wanted, link, target_is_directory=True)
                report.append(f"linked    .claude/skills/{name} -> {wanted.as_posix()}")
                continue
            except OSError as exc:  # no symlink support here (some Windows setups, some network filesystems)
                report.append(f"note      cannot create a link for {name} ({exc.strerror}); copying instead")
        shutil.copytree(target / ".agents/skills" / name, link)
        report.append(f"copied    .claude/skills/{name} (a copy: re-run install.py after every upgrade)")
    return report


def requirement_notes() -> list[str]:
    notes = []
    if sys.version_info < (3, 10):
        notes.append(f"note      Python {sys.version.split()[0]} found; the scripts need Python 3.10 or newer")
    try:
        import yaml  # noqa: F401
    except ImportError:
        notes.append("note      PyYAML is not installed for this interpreter; the scripts need it (pip install pyyaml)")
    return notes


def status(target: Path) -> int:
    manifest = read_manifest(target)
    if not manifest:
        print(f"{target}: the suite has not been installed here (no {MANIFEST})")
        return 1
    recorded = manifest.get("files", {})
    changed = [path for path, digest in sorted(recorded.items())
               if (target / path).is_file() and sha(target / path) != digest]
    missing = [path for path in sorted(recorded) if not (target / path).is_file()]
    waiting = [path for path in sorted(manifest.get("offered", {})) if (target / (path + ".suite-new")).is_file()]
    print(f"installed version {manifest.get('suite_version')} on {manifest.get('installed_at')}; this checkout is "
          f"{(SUITE / 'VERSION').read_text(encoding='utf-8').strip()}")
    for path in changed:
        print(f"edited    {path}")
    for path in missing:
        print(f"missing   {path}")
    for path in waiting:
        print(f"to merge  {path}: the suite's version is in {Path(path).name}.suite-new")
    print(f"{len(recorded)} files recorded, {len(changed)} edited, {len(missing)} missing, {len(waiting)} waiting for a merge")
    return 0


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--target", type=Path, required=True, help="root of the project to install into")
    cli.add_argument("--dry-run", action="store_true", help="report what would change; write nothing")
    cli.add_argument("--status", action="store_true", help="list installed files that were edited or removed")
    cli.add_argument("--claude-skills", choices=("link", "copy", "none"), default="link",
                     help="how .claude/skills gets the skills (default: relative links to .agents/skills)")
    args = cli.parse_args()
    target = args.target.expanduser().resolve()
    if not target.is_dir():
        cli.error(f"{target} is not a directory")
    if target == SUITE:
        cli.error("the target is this suite checkout; give the project you want to use the skills in")
    if args.status:
        return status(target)

    version = (SUITE / "VERSION").read_text(encoding="utf-8").strip()
    manifest = read_manifest(target)
    previous = manifest.get("suite_version")
    print(f"research-experiment-loop {version} -> {target}" + (f" (installed: {previous})" if previous else "")
          + (" [dry run]" if args.dry_run else ""))
    record, offers, report, conflicts = install_files(target, manifest.get("files", {}), manifest.get("offered", {}), args.dry_run)
    report += link_skills(target, args.claude_skills, args.dry_run)
    report += requirement_notes()
    if not (target / ".git").exists():
        report.append("note      the target is not a Git repository; runs record a commit, so run `git init` before the first experiment")
    if not args.dry_run:
        path = target / MANIFEST
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"suite": "research-experiment-loop", "suite_version": version,
                                    "installed_at": dt.date.today().isoformat(), "files": record, "offered": offers},
                                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n".join(report))
    if conflicts:
        print("Merge each *.suite-new file into yours (or replace yours with it), then delete the *.suite-new file: "
              "that tells the next run you have dealt with it.")
    initialized = (target / "docs/research/PROFILE.md").is_file()
    print("Next: " + ("re-run `python3 scripts/ops/research_init.py selfcheck` in the project to confirm the upgrade."
                      if initialized else
                      "open the project in your coding agent and ask it to initialize the research workflow (the research-init skill), "
                      "or preview what it will find with `python3 scripts/ops/research_init.py detect`."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
