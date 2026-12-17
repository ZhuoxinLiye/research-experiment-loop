"""Optional components are judged by what a project already uses, and never take over a file they did not write."""
import json

import research_profile
from check_research_docs import check
from conftest import run_script

NAV = "scripts/gitbook/generate_navigation.py"
INIT = "scripts/ops/research_init.py"
HOOK = "scripts/hooks/experiment_log_hook.py"
STATE = {
    "CURRENT": "status: no_active_plan\nlast_updated: 2026-01-05\nactive_change: none\nactive_changes: []\n"
               "current_plan: none\ncurrent_next_action: 提出第一个研究问题\nblocked_by: none\n",
    "DIRECTION": "status: active\nlast_updated: 2026-01-05\nresearch_question: 待定\npaper_position: 待定\n",
    "ACTIVE_PLAN": "status: no_active_plan\nlast_updated: 2026-01-05\nactive_experiment_count: 0\n"
                   "primary_experiment: none\nexperiments: []\n",
    "PROGRESS": "last_updated: 2026-01-05\nactive_change: none\nactive_changes: []\nactive_run: none\n"
                "status: not_started\nruns: []\n",
    "CLAIMS": "last_updated: 2026-01-05\n",
}
ARCHIVE = "# Archive\n\n```yaml\nexperiments: []\n```\n\n```yaml\nruns: []\n```\n"


def legacy_documents(root):
    """The state documents of a project that used the workflow before the profile existed."""
    docs = root / "docs/research"
    docs.mkdir(parents=True)
    for name, fields in STATE.items():
        (docs / f"{name}.md").write_text(f"---\n{fields}---\n# {name}\n", encoding="utf-8")
    (docs / "ARCHIVE.md").write_text(ARCHIVE, encoding="utf-8")


def test_installing_the_scripts_does_not_switch_optional_components_on(project):
    """Before the profile exists, only the files a component maintains count as evidence that it is in use."""
    legacy_documents(project)
    assert (project / NAV).is_file() and (project / HOOK).is_file()  # installed, never used
    assert research_profile.in_use(project) == {"navigation": "none", "experiment_log_hook": False}
    errors, notes, navigation = check(project, check_openspec=False)
    assert errors == [] and navigation is False and "PROFILE.md" in "\n".join(notes)
    context = run_script(project, "scripts/ops/research_context.py").stdout
    assert "导航=无" in context and "日志钩子=关" in context and "experiment_log_hook.py" not in context

    # a project that has been publishing with the generator and indexing with the hook keeps doing so
    assert run_script(project, NAV).returncode == 0
    (project / "experiment_logs/20260105_run").mkdir(parents=True)
    (project / "experiment_logs/20260105_run/report.md").write_text("# Report\n", encoding="utf-8")
    assert run_script(project, HOOK, "--backfill").returncode == 0
    assert run_script(project, NAV).returncode == 0  # the new index page is part of the navigation
    assert research_profile.in_use(project) == {"navigation": "gitbook", "experiment_log_hook": True}
    errors, _, navigation = check(project, check_openspec=False)
    assert errors == [] and navigation is True
    (project / "docs/notes.md").write_text("# A new page\n", encoding="utf-8")
    assert "navigation: stale docs/SUMMARY.md" in check(project, check_openspec=False)[0]
    recommended = json.loads(run_script(project, INIT, "detect").stdout)["recommended"]
    assert recommended["navigation"] == "gitbook" and recommended["experiment_log_hook"] is True


def test_a_hand_written_summary_is_neither_assumed_ours_nor_replaced(project):
    legacy_documents(project)
    summary = project / "docs/SUMMARY.md"
    summary.write_text("# Summary\n\n* [My own order](research/CURRENT.md)\n", encoding="utf-8")
    assert research_profile.in_use(project)["navigation"] == "none"
    assert check(project, check_openspec=False)[0] == []
    detected = json.loads(run_script(project, INIT, "detect").stdout)
    assert detected["recommended"]["navigation"] == "none"
    assert any("docs/SUMMARY.md was not written by" in note for note in detected["notes"])

    refused = run_script(project, NAV)
    assert refused.returncode == 1 and "kept docs/SUMMARY.md" in refused.stdout and "--adopt" in refused.stdout
    assert "My own order" in summary.read_text(encoding="utf-8")
    assert run_script(project, NAV, "--check").returncode == 1
    assert "My own order" in summary.read_text(encoding="utf-8")

    adopted = run_script(project, NAV, "--adopt")
    assert adopted.returncode == 0 and "updated docs/SUMMARY.md" in adopted.stdout
    assert research_profile.NAVIGATION_MARKER in summary.read_text(encoding="utf-8")
    assert run_script(project, NAV, "--check").returncode == 0 and run_script(project, NAV).returncode == 0


def test_the_markers_are_the_ones_the_components_write(project):
    """research_profile recognises the components by words that the components themselves must keep writing."""
    import experiment_log_hook

    assert experiment_log_hook.START_MARKER == research_profile.LOG_INDEX_MARKER
    assert f'MARKER = "{research_profile.NAVIGATION_MARKER}"' in (project / NAV).read_text(encoding="utf-8")
