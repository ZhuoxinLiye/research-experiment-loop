"""What must hold before this repository is published: nothing private, nothing dangling, nothing overstated."""
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import research_profile
import validate_research_loop as validator
from conftest import REPO

SKILLS = REPO / ".agents/skills"
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv"}


def publishable() -> list[Path]:
    """Every file a commit could carry: tracked, or untracked and not ignored."""
    try:
        listed = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                                cwd=REPO, capture_output=True, check=True).stdout.decode().split("\0")
        files = [REPO / name for name in listed if name]
    except (OSError, subprocess.CalledProcessError):  # an archive without Git metadata
        files = [p for p in REPO.rglob("*") if not SKIP_DIRS & set(p.relative_to(REPO).parts)]
    return sorted(p for p in files if p.is_file() and not p.is_symlink())


def text_of(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


TEXTS = {path: text for path in publishable() if (text := text_of(path)) is not None}
MARKDOWN = {path: text for path, text in TEXTS.items() if path.suffix == ".md"}


def prose(text: str) -> str:
    """Markdown without fenced code blocks, where placeholders and examples live."""
    return re.sub(r"^```[^\n]*\n.*?^```[^\n]*$", "", text, flags=re.M | re.S)


def test_versions_agree():
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    assert research_profile.SUITE_VERSION == version
    assert re.search(rf"^## {re.escape(version)}\b", (REPO / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)


PRIVATE = {
    "a home directory": (re.compile(r"/(?:home|Users)/([A-Za-z0-9_.-]+)"), {"user", "you", "name", "example"}),
    "an absolute data path": (re.compile(r"(?<![A-Za-z0-9_.~-])/(?:data|mnt|scratch|nfs|share[ds]?)\d*/[A-Za-z0-9_.-]+/"), set()),
    "a conda environment path": (re.compile(r"(?:ana|mini)conda\d?/envs/"), set()),
    "an e-mail address": (re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.[A-Za-z0-9.-]*[A-Za-z]{2,})"), {"example.com", "example.org"}),
    "an access token": (re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9-]{20,}|AKIA[0-9A-Z]{16})\b"), set()),
    "a private network address": (re.compile(r"\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b"), set()),
}


def test_nothing_private_is_published():
    found = []
    for path, text in TEXTS.items():
        for label, (pattern, allowed) in PRIVATE.items():
            for match in pattern.finditer(text):
                if (match.group(1) if match.groups() else None) in allowed:
                    continue
                line = text.count("\n", 0, match.start()) + 1
                found.append(f"{path.relative_to(REPO)}:{line}: {label}: {match.group(0)}")
    assert not found, "\n".join(found)


def test_no_build_leftovers_are_published():
    leftovers = [p.relative_to(REPO).as_posix() for p in publishable()
                 if p.name.endswith((".pyc", ".suite-new", ".tmp", ".orig", ".rej")) or "__pycache__" in p.parts]
    assert leftovers == []
    for path in ("docs/research", "experiment_logs", "openspec", ".research-loop"):
        assert not [p for p in publishable() if p.is_relative_to(REPO / path)], f"{path}/ belongs to a project, not to the suite"


def test_every_skill_is_named_described_and_linked_for_claude():
    names = sorted(p.name for p in SKILLS.iterdir())
    assert names, "no skills found"
    for name in names:
        front = yaml.safe_load((SKILLS / name / "SKILL.md").read_text(encoding="utf-8").split("---")[1])
        assert front["name"] == name and isinstance(front["description"], str) and front["description"].strip(), name
        assert "placeholder" not in front["description"].lower(), name
        link = REPO / ".claude/skills" / name
        assert link.is_symlink() and os.readlink(link) == f"../../.agents/skills/{name}", name
    assert sorted(p.name for p in (REPO / ".claude/skills").iterdir()) == names
    for required in validator.WORKFLOW_FILES:
        assert (REPO / required).is_file(), required


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower-case, drop punctuation, spaces to hyphens."""
    heading = re.sub(r"[`*_]", "", heading.strip()).lower()
    return re.sub(r"\s", "-", "".join(ch for ch in heading if ch.isalnum() or ch in " -_"))


def anchors(text: str) -> set[str]:
    return {slug(match) for match in re.findall(r"^#{1,6}\s+(.+?)\s*#*\s*$", prose(text), re.M)}


def test_relative_links_and_anchors_resolve():
    broken = []
    for path, text in MARKDOWN.items():
        for target in re.findall(r"\]\(([^\s)]+)\)", prose(text)):
            if re.match(r"^(?:[a-z][a-z0-9+.-]*:|<)", target, re.I):
                continue
            file_part, _, anchor = target.partition("#")
            destination = (path.parent / file_part).resolve() if file_part else path
            where = f"{path.relative_to(REPO)} -> {target}"
            if not destination.exists():
                broken.append(where + " (missing file)")
            elif anchor and destination.suffix == ".md" and anchor.lower() not in anchors(destination.read_text(encoding="utf-8")):
                broken.append(where + " (missing heading)")
            elif destination.exists() and REPO not in destination.parents and destination != REPO:
                broken.append(where + " (leaves the repository)")
    assert not broken, "\n".join(broken)


def test_paths_named_in_skills_docs_and_scripts_exist():
    """A skill that points at a script, or a script that points an agent at a skill, must point at something shipped."""
    missing = []
    for path, text in TEXTS.items():
        if path.suffix not in {".md", ".py", ".yaml"} or "tests" in path.relative_to(REPO).parts[:1]:
            continue
        for mention in set(re.findall(r"(?<![A-Za-z0-9_/.-])((?:scripts|\.agents/skills)/[A-Za-z0-9_/.-]+\.(?:py|sh|md))", text)):
            if not (REPO / mention).is_file():
                missing.append(f"{path.relative_to(REPO)}: {mention}")
    assert not missing, "\n".join(sorted(missing))


def test_the_rule_table_in_the_design_principles_matches_the_code():
    rows = re.findall(r"^\| ([^|]+) \| `(scripts/[^`]+)` \| `([^`]+)` \|$",
                      (REPO / "docs/design-principles.md").read_text(encoding="utf-8"), re.M)
    assert len(rows) >= 30, "the rule table was not found or has shrunk"
    stale = [f"{rule.strip()}: '{phrase}' is not in {script}" for rule, script, phrase in rows
             if not (REPO / script).is_file() or phrase not in (REPO / script).read_text(encoding="utf-8")]
    assert not stale, "\n".join(stale)


def test_scripts_use_only_the_standard_library_and_yaml():
    scripts = [p for p in TEXTS if p.suffix == ".py" and "tests" not in p.relative_to(REPO).parts[:1]]
    local = {p.stem for p in scripts}
    allowed_extra = {"fetch_paper.py": {"bs4"}}
    offenders = []
    for path in scripts:
        imported = set()
        for node in ast.walk(ast.parse(TEXTS[path])):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
        extra = imported - set(sys.stdlib_module_names) - {"yaml"} - local - allowed_extra.get(path.name, set())
        if extra:
            offenders.append(f"{path.relative_to(REPO)}: {', '.join(sorted(extra))}")
    assert not offenders, "\n".join(offenders)
    # the installer runs before anything is installed, so it cannot assume PyYAML is there
    top_level = {alias.name for node in ast.parse(TEXTS[REPO / "install.py"]).body
                 if isinstance(node, ast.Import) for alias in node.names}
    assert top_level and "yaml" not in top_level


@pytest.mark.skipif(sys.version_info < (3, 12), reason="the tokenizer reports f-string parts only from Python 3.12 on")
def test_no_f_string_needs_python_3_12():
    """PEP 701 forms (quote reuse, backslash, newline or comment inside {...}) are syntax errors on 3.10 and 3.11."""
    import io
    import tokenize

    found = []
    for path, text in TEXTS.items():
        if path.suffix != ".py":
            continue
        stack = []  # (quote character, is triple-quoted) of every f-string that is open
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            name, where = tokenize.tok_name[token.type], f"{path.relative_to(REPO)}:{token.start[0]}"
            if name == "FSTRING_START":
                quote = token.string.lstrip("rRbBfFuU")
                if stack and quote[0] == stack[-1][0] and not (stack[-1][1] and len(quote) == 1):
                    found.append(f"{where}: nested f-string reuses the enclosing quote")
                stack.append((quote[0], len(quote) == 3))
            elif name == "FSTRING_END":
                stack.pop()
            elif stack and name == "STRING":
                body = token.string.lstrip("rRbBuU")
                if body[0] == stack[-1][0] and not (stack[-1][1] and body[:3] not in ('"""', "'''")):
                    found.append(f"{where}: string inside an f-string expression reuses the enclosing quote")
                if "\\" in token.string:
                    found.append(f"{where}: backslash inside an f-string expression")
            elif stack and name in ("NL", "NEWLINE") and not stack[-1][1]:
                found.append(f"{where}: newline inside the expression of a single-quoted f-string")
            elif stack and name == "COMMENT":
                found.append(f"{where}: comment inside an f-string expression")
    assert not found, "\n".join(found)


def test_the_installer_ships_what_the_skills_need():
    sys.path.insert(0, str(REPO))
    import install
    payload = set(install.payload_files())
    assert set(validator.WORKFLOW_FILES) <= payload
    assert {f".agents/skills/research-experiment-{suffix}/SKILL.md" for suffix in validator.SKILLS} <= payload
    published = {p.relative_to(REPO).as_posix() for p in publishable()}
    in_payload_dirs = {name for name in published if name.startswith(tuple(folder + "/" for folder in install.PAYLOAD))}
    assert payload == in_payload_dirs, sorted(payload ^ in_payload_dirs)
    for executable in ("scripts/hooks/git/pre-commit", "scripts/hooks/start_experiment_log_watcher.sh"):
        assert os.access(REPO / executable, os.X_OK), executable


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_readmes_name_every_skill_and_script(readme):
    text = (REPO / readme).read_text(encoding="utf-8")
    for name in sorted(p.name for p in SKILLS.iterdir()):
        short = "`-" + name.removeprefix("research-experiment-") + "`"
        assert f"`{name}`" in text or (name.startswith("research-experiment-") and short in text), f"{readme} does not mention {name}"
    for script in sorted((REPO / "scripts/ops").glob("*.py")) + sorted((REPO / "scripts/literature").glob("*.py")):
        if script.name in {"research_profile.py", "validate_research_loop.py"}:
            continue  # internal modules behind the commands the README names
        assert script.name in text, f"{readme} does not mention {script.name}"


def test_both_readmes_have_the_same_sections():
    count = lambda name: len(re.findall(r"^## ", (REPO / name).read_text(encoding="utf-8"), re.M))  # noqa: E731
    assert count("README.md") == count("README.en.md")
