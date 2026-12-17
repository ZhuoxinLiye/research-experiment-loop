"""Initialization, the project profile and registration without the OpenSpec CLI."""
import json
import re

import yaml

import research_init
import research_profile
import validate_research_loop as validator
from check_research_docs import check
from conftest import run_script, write_change

INIT = "scripts/ops/research_init.py"
REGISTER = "scripts/ops/research_register.py"


def index_design_only(root, change):
    """Index one registered, design-only plan in the three owner documents."""
    plan = {"experiment_id": change, "status": "design_only", "openspec_change_id": change,
            "openspec_validation": "passed", "execution_authorized": False, "plan_path": f"openspec/changes/{change}"}
    pages = {
        "CURRENT": dict(status="planning", last_updated="2026-01-05", active_change=change, active_changes=[change],
                        current_plan="docs/research/ACTIVE_PLAN.md", current_next_action="等待用户确认设计", blocked_by="none"),
        "ACTIVE_PLAN": dict(status="design_only", last_updated="2026-01-05", active_experiment_count=1,
                            primary_experiment=change, experiments=[plan]),
        "PROGRESS": dict(last_updated="2026-01-05", active_change=change, active_changes=[change],
                         active_run="none", status="not_started", runs=[]),
    }
    for name, fields in pages.items():
        (root / "docs/research" / f"{name}.md").write_text("---\n" + yaml.safe_dump(fields, allow_unicode=True) + "---\n", encoding="utf-8")


def frontmatter(path):
    return yaml.safe_load(re.match(r"\A---\n(.*?)\n---", path.read_text(encoding="utf-8"), re.S).group(1))


def test_detect_reads_only_and_recommends_from_facts(project, monkeypatch):
    before = sorted(p.relative_to(project).as_posix() for p in project.rglob("*") if ".git/" not in p.as_posix())
    monkeypatch.setattr(research_init.shutil, "which", lambda name: None)
    facts = research_init.detect(project)
    assert facts["recommended"]["registration"] == "plain"
    assert facts["recommended"]["mode"] == "new"
    assert facts["profile_exists"] is False and not any(facts["state_documents"].values())
    assert any("openspec CLI not found" in note for note in facts["notes"])
    monkeypatch.setattr(research_init.shutil, "which", lambda name: "/usr/bin/" + name)
    assert research_init.detect(project)["recommended"]["registration"] == "openspec"
    after = sorted(p.relative_to(project).as_posix() for p in project.rglob("*") if ".git/" not in p.as_posix())
    assert before == after


def test_existing_material_recommends_adoption_and_is_listed(project):
    (project / "results").mkdir()
    (project / "experiment_logs/20250101_old_run").mkdir(parents=True)
    assert research_init.detect(project)["recommended"]["mode"] == "adopt"
    assert run_script(project, INIT, "apply", "--defaults", "--set", "registration=plain").returncode == 0
    profile = (project / "docs/research/PROFILE.md").read_text(encoding="utf-8")
    assert "`results/`" in profile and "`experiment_logs/`（1）" in profile
    assert "回溯登记" in frontmatter(project / "docs/research/CURRENT.md")["current_next_action"]
    assert (project / "experiment_logs/20250101_old_run").is_dir()  # nothing moved or renamed


def test_apply_writes_a_skeleton_the_checker_accepts(initialized):
    errors, _, navigation = check(initialized)
    assert errors == [] and navigation is False
    for name in ("PROFILE", "CURRENT", "DIRECTION", "ACTIVE_PLAN", "PROGRESS", "CLAIMS", "ARCHIVE"):
        assert (initialized / f"docs/research/{name}.md").is_file()
    agents = (initialized / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.count("research-loop:start") == 1 and "design_only" in agents
    assert "experiment_log_hook.py" not in agents  # the hook is off by default
    assert (initialized / "CLAUDE.md").read_text(encoding="utf-8") == "@AGENTS.md\n"
    assert "docs/literature/.cache/" in (initialized / ".gitignore").read_text(encoding="utf-8").splitlines()
    profile = frontmatter(initialized / "docs/research/PROFILE.md")
    assert profile["registration"] == "plain" and profile["suite_version"] == "0.2.0"
    assert research_profile.profile_errors(research_profile.load_profile(initialized)) == []


def test_apply_never_overwrites_and_keeps_text_outside_the_managed_block(initialized):
    current = initialized / "docs/research/CURRENT.md"
    current.write_text(current.read_text(encoding="utf-8") + "\n用户自己写的判断。\n", encoding="utf-8")
    agents = initialized / "AGENTS.md"
    agents.write_text("# 项目自己的规则\n\n不要动这一段。\n\n" + agents.read_text(encoding="utf-8") + "\n结尾的规则。\n", encoding="utf-8")
    claude = initialized / "CLAUDE.md"
    claude.write_text("# Own instructions\n", encoding="utf-8")
    done = run_script(initialized, INIT, "apply", "--defaults", "--set", "registration=plain", "--set", "experiment_log_hook=true")
    assert done.returncode == 0, done.stderr
    assert "kept      docs/research/CURRENT.md" in done.stdout
    assert "用户自己写的判断。" in current.read_text(encoding="utf-8")
    text = agents.read_text(encoding="utf-8")
    assert text.startswith("# 项目自己的规则\n\n不要动这一段。") and text.rstrip().endswith("结尾的规则。")
    assert text.count("research-loop:start") == 1 and "experiment_log_hook.py" in text
    assert claude.read_text(encoding="utf-8") == "# Own instructions\n" and "does not mention AGENTS.md" in done.stdout


def test_decisions_are_recorded_with_the_users_words_and_history_is_kept(project, tmp_path):
    answers = tmp_path / "answers.yaml"
    answers.write_text(yaml.safe_dump({
        "registration": "plain", "default_budget": "每次不超过 2 个 GPU 小时",
        "decisions": {"default_budget": "用户 2026-01-05：一次别超过两小时"}}, allow_unicode=True), encoding="utf-8")
    assert run_script(project, INIT, "apply", "--answers", answers).returncode == 0
    page = project / "docs/research/PROFILE.md"
    first = page.read_text(encoding="utf-8")
    assert "| `default_budget` | `每次不超过 2 个 GPU 小时` | 用户 2026-01-05：一次别超过两小时 |" in first
    assert "| `registration` | `plain` | 已指定，未记录用户原话 |" in first  # given without the user's words: not a default
    assert "| `literature_gate` | `true` | 默认值，未经用户确认 |" in first
    answers.write_text(yaml.safe_dump({"literature_gate": False,
                                       "decisions": {"literature_gate": "用户 2026-02-01：这个项目先不查文献"}},
                                      allow_unicode=True), encoding="utf-8")
    done = run_script(project, INIT, "apply", "--answers", answers)
    assert "updated   docs/research/PROFILE.md (literature_gate)" in done.stdout
    second = page.read_text(encoding="utf-8")
    assert "| `literature_gate` | `false` | 用户 2026-02-01：这个项目先不查文献 |" in second
    assert "用户 2026-01-05：一次别超过两小时" in second  # the earlier row stays
    profile = frontmatter(page)
    assert profile["literature_gate"] is False and profile["default_budget"] == "每次不超过 2 个 GPU 小时"


def test_dry_run_writes_nothing(project):
    done = run_script(project, INIT, "apply", "--defaults", "--dry-run")
    assert done.returncode == 0 and "created   docs/research/PROFILE.md" in done.stdout
    assert not (project / "docs").exists() and not (project / "AGENTS.md").exists()


def test_invalid_answers_are_rejected_before_anything_is_written(project):
    for override in ("registration=spreadsheet", "colour=blue", "mode=later", "literature_gate=maybe"):
        done = run_script(project, INIT, "apply", "--defaults", "--set", override)
        assert done.returncode == 1 and "ERROR" in done.stderr, override
    assert not (project / "docs").exists()


def test_english_profile_produces_english_documents_and_summary(project):
    assert run_script(project, INIT, "apply", "--defaults", "--set", "registration=plain", "--set", "language=en").returncode == 0
    assert "No active plan." in (project / "docs/research/CURRENT.md").read_text(encoding="utf-8")
    assert "Research experiment workflow" in (project / "AGENTS.md").read_text(encoding="utf-8")
    profile = frontmatter(project / "docs/research/PROFILE.md")
    assert profile["execution_authorization"].startswith("The user authorizes each run")
    context = run_script(project, "scripts/ops/research_context.py")
    assert context.returncode == 0 and "registration=plain" in context.stdout
    assert check(project)[0] == []


def test_selfcheck_proves_the_guard_rails_and_reports_broken_documents(initialized):
    done = run_script(initialized, INIT, "selfcheck")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.count("PASS") == 6 and "FAIL" not in done.stdout
    (initialized / "docs/research/CURRENT.md").write_text("no frontmatter\n", encoding="utf-8")
    broken = run_script(initialized, INIT, "selfcheck")
    assert broken.returncode == 1 and "FAIL  research documents fail the check" in broken.stdout


def test_context_explains_what_to_do_before_initialization(project):
    done = run_script(project, "scripts/ops/research_context.py")
    assert done.returncode == 1 and "research-init" in done.stderr
    assert run_script(project, INIT, "apply", "--defaults", "--set", "registration=plain").returncode == 0
    ready = run_script(project, "scripts/ops/research_context.py")
    assert ready.returncode == 0
    assert "登记=轻量" in ready.stdout and "校验命令  python3 scripts/ops/check_research_docs.py" in ready.stdout
    assert "当前无活动计划" in ready.stdout


def test_register_scaffold_cannot_pass_until_every_slot_is_filled(initialized):
    assert run_script(initialized, REGISTER, "new", "scale-ablation").returncode == 0
    change = initialized / "openspec/changes/scale-ablation"
    assert (change / "specs/scale-ablation/spec.md").is_file() and (change / ".openspec.yaml").is_file()
    unfilled = run_script(initialized, REGISTER, "check", "scale-ablation")
    assert unfilled.returncode == 1 and "unfilled slot" in unfilled.stdout
    # the project check sees the same thing, so a scaffold cannot be indexed as a finished design either
    index_design_only(initialized, "scale-ablation")
    assert any("unfilled slot" in error for error in check(initialized)[0])
    for path in change.rglob("*.md"):
        path.write_text(path.read_text(encoding="utf-8").replace("【待填】", "已写明"), encoding="utf-8")
    filled = run_script(initialized, REGISTER, "check", "scale-ablation")
    assert filled.returncode == 0 and "structure OK" in filled.stdout
    assert check(initialized)[0] == []
    digest = run_script(initialized, REGISTER, "digest", "scale-ablation").stdout.strip()
    assert digest == validator.protocol_digest(change) and len(digest) == 64
    assert run_script(initialized, REGISTER, "new", "scale-ablation").returncode == 1  # an id is never reused
    assert run_script(initialized, REGISTER, "new", "Bad_ID").returncode == 2
    assert run_script(initialized, REGISTER, "check", "missing-change").returncode == 1


def test_register_templates_follow_the_profile_language(project):
    assert run_script(project, INIT, "apply", "--defaults", "--set", "registration=plain", "--set", "language=en").returncode == 0
    assert run_script(project, REGISTER, "new", "probe-study", "--capability", "protocol").returncode == 0
    design = (project / "openspec/changes/probe-study/design.md").read_text(encoding="utf-8")
    assert "[TO FILL]" in design and "## Prior work" in design and "【待填】" not in design


def test_registered_design_only_plan_passes_with_plain_registration(initialized):
    write_change(initialized, "scale-ablation")
    index_design_only(initialized, "scale-ablation")
    assert check(initialized)[0] == []
    context = run_script(initialized, "scripts/ops/research_context.py")
    assert "计划  scale-ablation  (design_only)" in context.stdout and "执行授权  未记录为已授权" in context.stdout
    assert json.loads(json.dumps(research_init.detect(initialized)))["existing_material"]["registered_changes"] == 1
