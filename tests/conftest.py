"""Shared fixtures: every test works on a throwaway copy, never on the suite checkout or real results."""
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
for folder in ("scripts/ops", "scripts/hooks", "scripts/literature"):
    sys.path.insert(0, str(REPO / folder))


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def run_script(root, script, *args, **kwargs):
    """Run a suite script from the project copy, the way an agent would."""
    return subprocess.run([sys.executable, str(Path(root) / script), *map(str, args)],
                          cwd=root, capture_output=True, text=True, **kwargs)


@pytest.fixture
def project(tmp_path):
    """A fresh Git repository with the suite installed by install.py, not yet initialized."""
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    done = subprocess.run([sys.executable, str(REPO / "install.py"), "--target", str(root)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@localhost")
    return root


@pytest.fixture
def initialized(project):
    """The project after `research_init.py apply` with plain registration."""
    done = run_script(project, "scripts/ops/research_init.py", "apply", "--defaults", "--set", "registration=plain")
    assert done.returncode == 0, done.stderr
    return project


FILLED_CHANGE = {
    "proposal.md": "## Why\n\nDecide whether standardization changes accuracy.\n\n## What Changes\n\n- One paired comparison.\n",
    "design.md": "## Context\n\nPaired by seed; the interval is a bootstrap over seeds.\n",
    "tasks.md": "## 1. Preflight\n\n- [ ] 1.1 Verify row counts\n",
    "specs/protocol/spec.md": ("## ADDED Requirements\n\n### Requirement: Paired comparison\nThe analysis SHALL pair conditions by seed.\n\n"
                               "#### Scenario: Shared seeds\n- **WHEN** two conditions run\n- **THEN** they use the same seeds\n"),
}


def write_change(root, change, files=FILLED_CHANGE):
    for name, text in files.items():
        path = Path(root) / "openspec/changes" / change / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Path(root) / "openspec/changes" / change
