"""The installer: what it writes, what it refuses to overwrite, and how an upgrade treats local edits."""
import hashlib
import json
import os
import subprocess
import sys

import pytest

from conftest import REPO, git, run_script

INSTALL = REPO / "install.py"
MANIFEST = ".research-loop/installed.json"
SKILL = ".agents/skills/research-grill/SKILL.md"


def install(target, *args):
    return subprocess.run([sys.executable, str(INSTALL), "--target", str(target), *args], capture_output=True, text=True)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if ".git/" not in p.as_posix() + "/" and p.name != ".git")


@pytest.fixture
def bare(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    return root


def test_fresh_install_copies_the_suite_and_nothing_else(bare):
    done = install(bare)
    assert done.returncode == 0, done.stderr
    manifest = json.loads((bare / MANIFEST).read_text(encoding="utf-8"))
    assert manifest["suite_version"] == (REPO / "VERSION").read_text(encoding="utf-8").strip()
    assert all(sha(bare / path) == digest == sha(REPO / path) for path, digest in manifest["files"].items())
    for needed in ("scripts/ops/research_init.py", "scripts/ops/check_research_docs.py", "scripts/literature/fetch_paper.py",
                   "scripts/hooks/git/pre-commit", ".agents/skills/research-init/SKILL.md", SKILL):
        assert needed in manifest["files"], needed
    assert os.access(bare / "scripts/hooks/git/pre-commit", os.X_OK) and os.access(bare / "scripts/hooks/start_experiment_log_watcher.sh", os.X_OK)
    skills = sorted(p.name for p in (REPO / ".agents/skills").iterdir())
    for name in skills:
        link = bare / ".claude/skills" / name
        assert link.is_symlink() and os.readlink(link) == f"../../.agents/skills/{name}"
        assert (link / "SKILL.md").read_bytes() == (REPO / ".agents/skills" / name / "SKILL.md").read_bytes()
    # project decisions are not the installer's to make
    assert not (bare / "docs").exists() and not (bare / "AGENTS.md").exists() and not (bare / "CLAUDE.md").exists()
    assert subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=bare, capture_output=True).returncode == 1
    assert not [p for p in tree(bare) if "__pycache__" in p or p.endswith((".pyc", ".suite-new"))]
    assert "research-init skill" in done.stdout
    detected = json.loads(run_script(bare, "scripts/ops/research_init.py", "detect").stdout)
    assert detected["suite_version"] == manifest["suite_version"] and detected["profile_exists"] is False


def test_running_it_again_changes_nothing(bare):
    assert install(bare).returncode == 0
    before = {path: sha(bare / path) for path in tree(bare) if (bare / path).is_file()}
    again = install(bare)
    assert again.returncode == 0 and "0 created, 0 updated" in again.stdout and "0 conflicts" in again.stdout
    assert {path: sha(bare / path) for path in tree(bare) if (bare / path).is_file()} == before


def test_dry_run_writes_nothing(bare):
    done = install(bare, "--dry-run")
    assert done.returncode == 0 and "created   " + SKILL in done.stdout and "would link .claude/skills/research-grill" in done.stdout
    assert tree(bare) == []


def test_local_edits_survive_and_only_a_changed_suite_file_needs_a_merge(bare):
    assert install(bare).returncode == 0
    mine = bare / SKILL
    mine.write_text(mine.read_text(encoding="utf-8") + "\n## 本项目的补充\n\n只在本组使用的规则。\n", encoding="utf-8")
    again = install(bare)
    assert f"kept      {SKILL}: your edits" in again.stdout and "0 conflicts" in again.stdout
    assert "只在本组使用的规则。" in mine.read_text(encoding="utf-8") and not mine.with_name("SKILL.md.suite-new").exists()

    # the same edit against an older installed version: the suite has moved on, so the user must merge
    manifest_path = bare / MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"][SKILL] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    upgrade = install(bare)
    assert f"conflict  {SKILL}: edited since it was installed" in upgrade.stdout and "1 conflicts" in upgrade.stdout
    assert "只在本组使用的规则。" in mine.read_text(encoding="utf-8")
    side = mine.with_name("SKILL.md.suite-new")
    assert side.read_bytes() == (REPO / SKILL).read_bytes()
    # until the side file is dealt with, every run says so
    waiting = install(bare)
    assert "1 conflicts" in waiting.stdout and side.is_file()
    assert f"to merge  {SKILL}" in install(bare, "--status").stdout
    # the user takes the suite's version: the next run is clean and the side file is theirs to delete
    mine.write_bytes(side.read_bytes())
    side.unlink()
    clean = install(bare)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert "0 conflicts" in clean.stdout and manifest["files"][SKILL] == sha(REPO / SKILL) and SKILL not in manifest["offered"]


def test_a_hand_merged_file_stops_being_a_conflict_until_the_suite_changes_again(bare):
    assert install(bare).returncode == 0
    mine = bare / SKILL
    side = mine.with_name("SKILL.md.suite-new")
    manifest_path = bare / MANIFEST

    def pretend_the_installed_version_was_older():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["files"][SKILL] = "0" * 64
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    mine.write_text(mine.read_text(encoding="utf-8") + "\n本组的补充。\n", encoding="utf-8")
    pretend_the_installed_version_was_older()
    assert "1 conflicts" in install(bare).stdout and side.is_file()
    # a real merge: the result is neither the old file nor the suite's
    merged = side.read_text(encoding="utf-8") + "\n本组的补充（已并入新版）。\n"
    mine.write_text(merged, encoding="utf-8")
    side.unlink()
    for _ in range(2):  # and it stays quiet on later runs
        done = install(bare)
        assert "0 conflicts" in done.stdout and f"kept      {SKILL}: your version" in done.stdout
        assert not side.exists() and mine.read_text(encoding="utf-8") == merged
    assert "0 waiting for a merge" in install(bare, "--status").stdout
    # the suite moves on once more: what was offered before is no longer its current version
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["offered"][SKILL] = "2" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    again = install(bare)
    assert "1 conflicts" in again.stdout and side.read_bytes() == (REPO / SKILL).read_bytes()
    assert mine.read_text(encoding="utf-8") == merged


def test_an_untouched_file_from_an_older_version_is_upgraded_in_place(bare):
    assert install(bare).returncode == 0
    script = bare / "scripts/ops/research_context.py"
    script.write_text("# what an older release shipped\n", encoding="utf-8")
    manifest_path = bare / MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["scripts/ops/research_context.py"] = sha(script)
    manifest["suite_version"] = "0.1.0"
    manifest["files"]["scripts/ops/retired_helper.py"] = "1" * 64
    (bare / "scripts/ops/retired_helper.py").write_text("# removed upstream\n", encoding="utf-8")
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    upgrade = install(bare)
    assert "(installed: 0.1.0)" in upgrade.stdout and "updated   scripts/ops/research_context.py" in upgrade.stdout
    assert script.read_bytes() == (REPO / "scripts/ops/research_context.py").read_bytes()
    assert "obsolete  scripts/ops/retired_helper.py" in upgrade.stdout and (bare / "scripts/ops/retired_helper.py").is_file()


def test_an_untouched_copy_of_a_hand_installed_release_is_upgraded_without_a_merge(bare, monkeypatch):
    """Version 0.1 had no installer: files were copied by hand, so no record says the project never edited them."""
    sys.path.insert(0, str(REPO))
    import install as installer

    old_text = "---\nname: research-grill\ndescription: what 0.1 shipped\n---\n"
    untouched, edited = bare / SKILL, bare / ".agents/skills/handoff/SKILL.md"
    for path in (untouched, edited):
        path.parent.mkdir(parents=True)
    untouched.write_text(old_text, encoding="utf-8")
    edited.write_text("---\nname: handoff\ndescription: 0.1 plus the project's own changes\n---\n", encoding="utf-8")
    monkeypatch.setattr(installer, "released_hashes", lambda: {
        SKILL: {sha(untouched)}, ".agents/skills/handoff/SKILL.md": {"3" * 64}})
    record, offers, report, conflicts = installer.install_files(bare, {}, {}, dry_run=False)
    assert f"updated   {SKILL}" in report and untouched.read_bytes() == (REPO / SKILL).read_bytes()
    assert conflicts == 1 and "0.1 plus the project's own changes" in edited.read_text(encoding="utf-8")
    assert edited.with_name("SKILL.md.suite-new").is_file() and list(offers) == [".agents/skills/handoff/SKILL.md"]


def test_the_recorded_release_hashes_are_well_formed_and_match_the_tag_when_it_is_present():
    releases = json.loads((REPO / "release-hashes.json").read_text(encoding="utf-8"))
    assert "0.1.0" in releases
    sys.path.insert(0, str(REPO))
    import install as installer
    for version, files in releases.items():
        assert files, version
        for path, digest in files.items():
            assert path.startswith(tuple(folder + "/" for folder in installer.PAYLOAD)), path
            assert len(digest) == 64 and set(digest) <= set("0123456789abcdef"), path
    assert installer.released_hashes()[".agents/skills/research-grill/SKILL.md"] == {releases["0.1.0"][".agents/skills/research-grill/SKILL.md"]}
    tagged = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "v0.1.0^{commit}"], cwd=REPO, capture_output=True)
    if tagged.returncode:
        pytest.skip("no v0.1.0 tag in this checkout to compare with")
    for path, digest in releases["0.1.0"].items():
        blob = subprocess.run(["git", "show", f"v0.1.0:{path}"], cwd=REPO, capture_output=True, check=True).stdout
        assert hashlib.sha256(blob).hexdigest() == digest, path


def test_files_and_skills_that_were_already_there_are_not_replaced(bare):
    theirs = bare / ".agents/skills/grilling/SKILL.md"
    theirs.parent.mkdir(parents=True)
    theirs.write_text("---\nname: grilling\ndescription: the project's own version\n---\n", encoding="utf-8")
    own_link = bare / ".claude/skills/handoff"
    own_link.mkdir(parents=True)
    (own_link / "SKILL.md").write_text("---\nname: handoff\ndescription: another handoff skill\n---\n", encoding="utf-8")
    done = install(bare)
    assert done.returncode == 0
    assert "conflict  .agents/skills/grilling/SKILL.md: was not installed by this suite" in done.stdout
    assert "the project's own version" in theirs.read_text(encoding="utf-8")
    assert theirs.with_name("SKILL.md.suite-new").read_bytes() == (REPO / ".agents/skills/grilling/SKILL.md").read_bytes()
    assert "conflict  .claude/skills/handoff: exists and is not a link" in done.stdout
    assert "another handoff skill" in (own_link / "SKILL.md").read_text(encoding="utf-8") and not own_link.is_symlink()
    assert ".agents/skills/grilling/SKILL.md" not in json.loads((bare / MANIFEST).read_text(encoding="utf-8"))["files"]
    assert "Merge each *.suite-new file" in done.stdout
    # keeping their own file is a decision too: once the offered copy is deleted, the installer stops asking
    theirs.with_name("SKILL.md.suite-new").unlink()
    settled = install(bare)
    assert "0 conflicts" in settled.stdout.splitlines()[[i for i, line in enumerate(settled.stdout.splitlines()) if line.startswith("files:")][0]]
    assert "the project's own version" in theirs.read_text(encoding="utf-8") and not theirs.with_name("SKILL.md.suite-new").exists()
    assert ".agents/skills/grilling/SKILL.md" not in json.loads((bare / MANIFEST).read_text(encoding="utf-8"))["files"]


def test_skills_can_be_copied_or_left_out_for_claude(bare):
    assert install(bare, "--claude-skills", "none").returncode == 0
    assert not (bare / ".claude").exists()
    assert install(bare, "--claude-skills", "copy").returncode == 0
    copy = bare / ".claude/skills/research-init"
    assert copy.is_dir() and not copy.is_symlink() and (copy / "SKILL.md").read_bytes() == (REPO / ".agents/skills/research-init/SKILL.md").read_bytes()
    again = install(bare, "--claude-skills", "copy")
    assert "conflict" not in again.stdout.replace("0 conflicts", "")


def test_status_lists_what_changed_since_installation(bare):
    assert install(bare, "--status").returncode == 1
    assert install(bare).returncode == 0
    (bare / SKILL).write_text("edited\n", encoding="utf-8")
    (bare / "scripts/literature/check_quotes.py").unlink()
    report = install(bare, "--status")
    assert report.returncode == 0 and f"edited    {SKILL}" in report.stdout
    assert "missing   scripts/literature/check_quotes.py" in report.stdout and "1 edited, 1 missing" in report.stdout


def test_wrong_targets_are_refused(tmp_path):
    assert install(REPO).returncode == 2
    assert install(tmp_path / "does-not-exist").returncode == 2
    plain = tmp_path / "not-a-repo"
    plain.mkdir()
    done = install(plain)
    assert done.returncode == 0 and "not a Git repository" in done.stdout
