"""Run identity, checkpoints, the commit guard and the experiment log index."""
import json
import os
import subprocess
import sys

import pytest
import yaml

import experiment_log_hook as log_hook
import research_run_support as support
import validate_research_loop as validator
from check_research_docs import check
from conftest import REPO, git, run_script, write_change

GUARD = REPO / "scripts/ops/check_research_commit.py"
CONTEXT = REPO / "scripts/ops/research_context.py"
CHANGE = "scale-ablation"
RUN = "experiment_logs/20260105_scale_ablation"


def page(root, name, fields):
    path = root / "docs/research" / (name + ".md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("---\n" + yaml.safe_dump(fields, allow_unicode=True) + "---\n", encoding="utf-8")


def plan_state(root, status, **plan_fields):
    """Index one registered plan in the three owner documents, as the register skill would."""
    plan = {"experiment_id": CHANGE, "status": status, "openspec_change_id": CHANGE, "openspec_validation": "passed",
            "execution_authorized": False, "plan_path": f"openspec/changes/{CHANGE}", **plan_fields}
    current = {"draft": "planning", "design_only": "planning", "frozen": "frozen", "active": "running"}[status]
    page(root, "CURRENT", dict(status=current, last_updated="2026-01-05", active_change=CHANGE, active_changes=[CHANGE],
                               current_plan="docs/research/ACTIVE_PLAN.md", current_next_action="按冻结协议继续",
                               blocked_by="none"))
    page(root, "ACTIVE_PLAN", dict(status=status, last_updated="2026-01-05", active_experiment_count=1,
                                   primary_experiment=CHANGE, experiments=[plan]))
    return plan


@pytest.fixture
def frozen(initialized):
    """A registered, frozen plan with one committed runner; execution is not authorized yet."""
    root = initialized
    change = write_change(root, CHANGE)
    (root / "src").mkdir()
    (root / "src/runner.py").write_text("print('measure')\n", encoding="utf-8")
    (root / "docs/research/decisions.md").write_text("# 决定记录\n\n## 设计确认\n\n用户 2026-01-05：设计可以。\n", encoding="utf-8")
    plan_state(root, "frozen", design_confirmed=True, protocol_frozen=True,
               design_decision_ref="docs/research/decisions.md#设计确认",
               protocol_sha256=validator.protocol_digest(change))
    page(root, "PROGRESS", dict(last_updated="2026-01-05", active_change=CHANGE, active_changes=[CHANGE],
                                active_run="none", status="not_started", runs=[]))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "freeze protocol")
    assert check(root)[0] == []
    return root


def front(root, name):
    return yaml.safe_load((root / "docs/research" / f"{name}.md").read_text(encoding="utf-8").split("---")[1])


def authorize(root):
    plan = yaml.safe_load((root / "docs/research/ACTIVE_PLAN.md").read_text(encoding="utf-8").split("---")[1])["experiments"][0]
    plan.pop("experiment_id"), plan.pop("status"), plan.pop("openspec_change_id"), plan.pop("plan_path")
    plan.update(execution_authorized=True, execution_decision_ref="docs/research/decisions.md#设计确认")
    plan_state(root, "frozen", **plan)


CONFIG = {"data_revision": "toy-v1", "seed": 0, "n_seeds": 20}


def test_no_run_without_a_frozen_and_authorized_plan(frozen):
    with pytest.raises(PermissionError, match="execution is not authorized"):
        support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=frozen)
    assert not (frozen / RUN).exists()
    # the same refusal from the shell, as a runner script would hit it
    (frozen / "config.json").write_text(json.dumps(CONFIG), encoding="utf-8")
    shell = run_script(frozen, "scripts/ops/research_run_support.py", "init", "--run", RUN, "--change", CHANGE,
                       "--config", "config.json", "--source", "src/runner.py", "--", "python3", "src/runner.py")
    assert shell.returncode == 1 and "design-only plans stay unexecuted" in shell.stderr
    plan_state(frozen, "design_only")
    with pytest.raises(PermissionError, match="not frozen"):
        support.initialize(RUN, CHANGE, CONFIG, [], ["true"], root=frozen)
    with pytest.raises(RuntimeError, match="expected exactly one indexed plan"):
        support.initialize(RUN, "another-change", CONFIG, [], ["true"], root=frozen)


def test_protocol_edit_after_freeze_blocks_the_run(frozen):
    authorize(frozen)
    design = frozen / f"openspec/changes/{CHANGE}/design.md"
    design.write_text(design.read_text(encoding="utf-8") + "\nThe statistical unit is now the item.\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="differ from the frozen hash"):
        support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=frozen)
    assert not (frozen / RUN).exists()


def test_identity_is_complete_and_the_checker_accepts_the_run(frozen):
    authorize(frozen)
    for bad, message in (({"seed": 0}, "config needs data_revision"), ({"data_revision": "toy-v1"}, "config needs seed")):
        with pytest.raises(ValueError, match=message):
            support.initialize(RUN, CHANGE, bad, [], ["true"], root=frozen)
    with pytest.raises(ValueError, match="source files not found"):
        support.initialize(RUN, CHANGE, CONFIG, ["src/missing.py"], ["true"], root=frozen)
    assert not (frozen / RUN).exists()

    manifest = support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py", "--seeds", "20"], root=frozen)
    assert manifest["status"] == "preflight" and manifest["experiment_id"] == CHANGE
    # the authorization edit is not committed yet, so the run is dirty and says which files differ
    assert manifest["git_dirty"] is True and "docs/research/ACTIVE_PLAN.md" in manifest["git_dirty_paths"]
    assert not any(path.startswith("experiment_logs/") for path in manifest["git_dirty_paths"])
    assert manifest["command"] == "python3 src/runner.py --seeds 20" and manifest["seed"] == 0
    closure = json.loads((frozen / RUN / "code_closure.json").read_text(encoding="utf-8"))
    assert "src/runner.py" in closure and "scripts/ops/validate_research_loop.py" in closure
    assert json.loads((frozen / RUN / "config.json").read_text(encoding="utf-8"))["protocol_sha256"] == manifest["protocol_sha256"]
    with pytest.raises(RuntimeError, match="run already exists"):
        support.initialize(RUN, CHANGE, CONFIG, [], ["true"], root=frozen)

    # creating the identity already indexes the run, so no run exists that the pages do not know of
    progress = front(frozen, "PROGRESS")
    assert progress["active_run"] == "20260105_scale_ablation" and progress["status"] == "preflight"
    assert front(frozen, "ACTIVE_PLAN")["status"] == "frozen" and check(frozen)[0] == []

    support.checkpoint(RUN, "running", "identity verified; 0/20 seeds", "wait for the runner", root=frozen, **support.start_fields())
    progress = front(frozen, "PROGRESS")
    assert progress["active_run"] == "20260105_scale_ablation" and progress["status"] == "running"
    assert progress["runs"][0]["manifest_path"] == RUN + "/manifest.json"
    # the checkpoint also brings the plan and the front page in step: nobody has to remember to say "active/running"
    assert front(frozen, "ACTIVE_PLAN")["experiments"][0]["status"] == "active"
    current = front(frozen, "CURRENT")
    assert current["status"] == "running" and current["current_next_action"] == "wait for the runner"
    assert check(frozen)[0] == []

    support.checkpoint(RUN, "completed", "20/20 seeds; rows verified", "review", root=frozen)
    progress = yaml.safe_load((frozen / "docs/research/PROGRESS.md").read_text(encoding="utf-8").split("---")[1])
    assert len(progress["runs"]) == 1 and progress["runs"][0]["status"] == "completed"
    assert check(frozen)[0] == []
    context = run_script(frozen, "scripts/ops/research_context.py")
    assert "运行  20260105_scale_ablation  (completed)" in context.stdout and "20/20 seeds; rows verified" in context.stdout


def test_verify_detects_config_source_and_protocol_drift(frozen):
    authorize(frozen)
    git(frozen, "add", "-A")
    git(frozen, "commit", "-qm", "authorize")
    (frozen / "experiment_logs/earlier_untracked_result").mkdir(parents=True)
    (frozen / "experiment_logs/earlier_untracked_result/out.txt").write_text("x\n", encoding="utf-8")
    manifest = support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=frozen)
    assert manifest["git_dirty"] is False and manifest["git_dirty_paths"] == []  # result files are not code
    assert support.verify(RUN, root=frozen)["run_id"] == "20260105_scale_ablation"
    runner = frozen / "src/runner.py"
    original = runner.read_text(encoding="utf-8")
    runner.write_text(original + "# changed after the run started\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="source drift: src/runner.py"):
        support.verify(RUN, root=frozen)
    runner.write_text(original, encoding="utf-8")
    config = frozen / RUN / "config.json"
    saved = config.read_text(encoding="utf-8")
    config.write_text(saved.replace('"n_seeds": 20', '"n_seeds": 5'), encoding="utf-8")
    with pytest.raises(RuntimeError, match="config drift"):
        support.verify(RUN, root=frozen)
    config.write_text(saved, encoding="utf-8")
    spec = frozen / f"openspec/changes/{CHANGE}/specs/protocol/spec.md"
    spec.write_text(spec.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="protocol drift"):
        support.verify(RUN, root=frozen)
    shell = run_script(frozen, "scripts/ops/research_run_support.py", "verify", "--run", RUN)
    assert shell.returncode == 1 and "protocol drift" in shell.stderr


RUNNERS = {
    "quiet": "import sys\nprint('measuring')\n",
    "failing": "import sys\nprint('out of memory', file=sys.stderr)\nsys.exit(3)\n",
    "reporting": ("import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/ops'))\n"
                  "import research_run_support as support\n"
                  "support.checkpoint(sys.argv[1], 'invalid', 'row count is 79, expected 80', 'fix the runner, then a new run')\n"),
    "slow": "import time\ntime.sleep(60)\n",
}


@pytest.fixture
def runnable(frozen):
    """A frozen, authorized plan with small runners of each kind, everything committed."""
    authorize(frozen)
    for name, text in RUNNERS.items():
        (frozen / f"src/{name}.py").write_text(text, encoding="utf-8")
    git(frozen, "add", "-A")
    git(frozen, "commit", "-qm", "authorize; add runners")
    return frozen


def launch(root, run, kind, *extra):
    support.initialize(run, CHANGE, CONFIG, [f"src/{kind}.py"], [sys.executable, f"src/{kind}.py", run, *extra], root=root)
    return run_script(root, "scripts/ops/research_run_support.py", "exec", "--run", run)


def manifest_of(root, run):
    return json.loads((root / run / "manifest.json").read_text(encoding="utf-8"))


def test_exec_records_the_process_and_how_it_ended_with_no_agent_attached(runnable):
    root = runnable
    done = launch(root, RUN, "quiet")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "running as process" in done.stdout and "20260105_scale_ablation: completed (process exited with status 0)" in done.stdout
    assert "documents: OK" in done.stdout
    manifest = manifest_of(root, RUN)
    assert manifest["status"] == "completed" and manifest["exit_code"] == 0 and manifest["ended_at"] and manifest["started_at"]
    assert isinstance(manifest["pid"], int) and support.process_state(manifest) == "gone"
    log = (root / RUN / "logs/driver.log").read_text(encoding="utf-8")
    assert "starting: " in log and "measuring" in log and "recorded as completed; documents: OK" in log
    # the pages followed without anyone editing them, and say what comes next
    assert front(root, "ACTIVE_PLAN")["experiments"][0]["status"] == "active"
    assert front(root, "PROGRESS")["status"] == "completed"
    assert "research-experiment-review" in front(root, "CURRENT")["current_next_action"]
    assert check(root)[0] == []
    brief = run_script(root, "scripts/ops/research_context.py").stdout
    assert "需要处理（1 项）" in brief and "计划 scale-ablation 的运行都已结束（completed 1），计划仍记为 active" in brief
    again = run_script(root, "scripts/ops/research_run_support.py", "exec", "--run", RUN)
    assert again.returncode == 1 and "results are not overwritten" in again.stderr


def test_exec_records_a_failure_and_resumes_only_when_told_to(runnable):
    root = runnable
    done = launch(root, RUN, "failing")
    assert done.returncode == 3 and "interrupted (process exited with status 3)" in done.stdout
    manifest = manifest_of(root, RUN)
    assert manifest["status"] == "interrupted" and manifest["exit_code"] == 3
    assert "out of memory" in (root / RUN / "logs/driver.log").read_text(encoding="utf-8")
    current = front(root, "CURRENT")
    assert "exec --resume" in current["current_next_action"] and RUN + "/logs/driver.log" in current["current_next_action"]
    assert check(root)[0] == []
    plain = run_script(root, "scripts/ops/research_run_support.py", "exec", "--run", RUN)
    assert plain.returncode == 1 and "started before (interrupted)" in plain.stderr and "--resume" in plain.stderr
    resumed = run_script(root, "scripts/ops/research_run_support.py", "exec", "--run", RUN, "--resume")
    assert resumed.returncode == 3 and manifest_of(root, RUN)["status"] == "interrupted"


def test_exec_keeps_what_the_runner_said_about_its_own_end(runnable):
    root = runnable
    done = launch(root, RUN, "reporting")
    assert done.returncode == 0, done.stdout + done.stderr
    manifest = manifest_of(root, RUN)
    # exit status 0, but the runner found its output incomplete: that verdict stands
    assert manifest["status"] == "invalid" and manifest["last_verified_progress"] == "row count is 79, expected 80"
    assert manifest["exit_code"] == 0 and front(root, "PROGRESS")["status"] == "invalid" and check(root)[0] == []


def test_exec_refuses_when_the_plan_or_the_code_changed_since_the_run_was_created(runnable):
    root = runnable
    support.initialize(RUN, CHANGE, CONFIG, ["src/quiet.py"], [sys.executable, "src/quiet.py"], root=root)
    runner = root / "src/quiet.py"
    original = runner.read_text(encoding="utf-8")
    runner.write_text(original + "# edited after the run was created\n", encoding="utf-8")
    drifted = run_script(root, "scripts/ops/research_run_support.py", "exec", "--run", RUN)
    assert drifted.returncode == 1 and "source drift: src/quiet.py" in drifted.stderr
    runner.write_text(original, encoding="utf-8")
    page = root / "docs/research/ACTIVE_PLAN.md"
    page.write_text(page.read_text(encoding="utf-8").replace("execution_authorized: true", "execution_authorized: false"), encoding="utf-8")
    refused = run_script(root, "scripts/ops/research_run_support.py", "exec", "--run", RUN)
    assert refused.returncode == 1 and "execution is not authorized" in refused.stderr
    assert manifest_of(root, RUN)["status"] == "preflight" and not (root / RUN / "logs/driver.log").exists()


def test_a_run_whose_process_is_gone_is_found_at_the_next_session_start(runnable):
    root = runnable
    support.initialize(RUN, CHANGE, CONFIG, ["src/slow.py"], [sys.executable, "src/slow.py"], root=root)
    sleeper = subprocess.Popen([sys.executable, "src/slow.py"], cwd=root)
    try:
        support.checkpoint(RUN, "running", "0/20", "wait", root=root, **support.start_fields(sleeper.pid))
        assert support.process_state(manifest_of(root, RUN)) == "alive"
        quiet = run_script(root, "scripts/ops/research_context.py", "--pending")
        assert quiet.returncode == 0 and "需要处理  无" in quiet.stdout
        running = run_script(root, "scripts/ops/research_run_support.py", "exec", "--run", RUN)
        assert running.returncode == 1 and f"already running as process {sleeper.pid}" in running.stderr
    finally:
        sleeper.kill()
        sleeper.wait()
    # the machine was rebooted, or the job was killed: nothing recorded the end
    assert support.process_state(manifest_of(root, RUN)) == "gone"
    pending = run_script(root, "scripts/ops/research_context.py", "--pending")
    assert pending.returncode == 1 and f"运行 20260105_scale_ablation 记录为 running，但进程 {sleeper.pid} 已不在本机" in pending.stdout
    assert "logs/driver.log" in pending.stdout
    # the same record read on another machine: said, not guessed
    manifest = manifest_of(root, RUN)
    assert support.process_state({**manifest, "server_id": "another-host"}) == "elsewhere"
    assert support.process_state({**manifest, "pid": os.getpid(), "start_ticks": "1"}) == "gone"  # the number was reused
    assert support.process_state({**manifest, "pid": "not_started"}) == "unknown"
    support.checkpoint(RUN, "interrupted", "killed at 0/20", "resume", root=root)
    assert run_script(root, "scripts/ops/research_context.py", "--pending").returncode == 0


def test_session_start_lists_what_no_one_finished(runnable):
    root = runnable
    support.initialize(RUN, CHANGE, CONFIG, ["src/quiet.py"], [sys.executable, "src/quiet.py"], root=root)
    # a run of a live plan that never reached the index: its record is put back by the next checkpoint
    progress = root / "docs/research/PROGRESS.md"
    saved = progress.read_text(encoding="utf-8")
    page(root, "PROGRESS", dict(last_updated="2026-01-05", active_change=CHANGE, active_changes=[CHANGE],
                                active_run="none", status="not_started", runs=[]))
    pending = run_script(root, "scripts/ops/research_context.py", "--pending")
    assert pending.returncode == 1 and f"{RUN}/manifest.json 属于活动计划 {CHANGE}，却不在运行索引" in pending.stdout
    progress.write_text(saved, encoding="utf-8")
    assert run_script(root, "scripts/ops/research_context.py", "--pending").returncode == 0

    # a failed check is shown first, with the command that repairs derived fields; the brief itself still prints
    current = root / "docs/research/CURRENT.md"
    current.write_text(current.read_text(encoding="utf-8").replace("status: frozen", "status: reviewing"), encoding="utf-8")
    brief = run_script(root, "scripts/ops/research_context.py")
    assert brief.returncode == 0 and "计划  scale-ablation  (frozen)" in brief.stdout
    assert "需要处理（1 项）\n  1. 校验不通过：CURRENT: status conflicts with primary plan status" in brief.stdout
    assert "scripts/ops/research_state.py sync" in brief.stdout
    assert run_script(root, "scripts/ops/research_state.py", "sync").returncode == 0
    assert "需要处理  无" in run_script(root, "scripts/ops/research_context.py").stdout


def test_the_commit_guard_can_require_the_document_check(runnable):
    root = runnable
    guard = [sys.executable, str(root / "scripts/ops/check_research_commit.py")]
    current = root / "docs/research/CURRENT.md"
    current.write_text(current.read_text(encoding="utf-8").replace("status: frozen", "status: reviewing"), encoding="utf-8")
    git(root, "add", "docs/research/CURRENT.md")
    # the staged snapshot keeps every record, so the plain guard passes; with --documents the inconsistency stops the commit
    assert subprocess.run(guard, cwd=root, capture_output=True, text=True).returncode == 0
    strict = subprocess.run([*guard, "--documents"], cwd=root, capture_output=True, text=True)
    assert strict.returncode == 1 and "documents: CURRENT: status conflicts with primary plan status" in strict.stderr
    assert "research_state.py sync" in strict.stderr
    # the shipped hook is the strict form, and Git runs it
    git(root, "config", "core.hooksPath", "scripts/hooks/git")
    blocked = subprocess.run(["git", "commit", "-qm", "results"], cwd=root, capture_output=True, text=True)
    assert blocked.returncode != 0 and "status conflicts with primary plan status" in blocked.stderr
    assert run_script(root, "scripts/ops/research_state.py", "sync").returncode == 0
    git(root, "add", "docs/research/CURRENT.md")
    git(root, "commit", "-qm", "results")
    # a commit that touches no research state is not held up by the state of the documents
    current.write_text(current.read_text(encoding="utf-8").replace("status: frozen", "status: reviewing"), encoding="utf-8")
    (root / "src/quiet.py").write_text("print('changed')\n", encoding="utf-8")
    git(root, "add", "src/quiet.py")
    git(root, "commit", "-qm", "code only")


def test_run_needs_a_commit_to_anchor_to(initialized):
    change = write_change(initialized, CHANGE)
    (initialized / "docs/research/decisions.md").write_text("用户 2026-01-05：可以运行。\n", encoding="utf-8")
    plan_state(initialized, "frozen", design_confirmed=True, protocol_frozen=True, execution_authorized=True,
               design_decision_ref="docs/research/decisions.md", execution_decision_ref="docs/research/decisions.md",
               protocol_sha256=validator.protocol_digest(change))
    with pytest.raises(RuntimeError, match="no Git commit"):
        support.initialize(RUN, CHANGE, CONFIG, [], ["true"], root=initialized)
    assert not (initialized / RUN).exists()


def test_guard_reads_staged_snapshot_and_allows_archival_move(tmp_path):
    def git_(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    def guard():
        return subprocess.run([sys.executable, GUARD], cwd=tmp_path, capture_output=True, text=True)

    git_("init", "-q")
    git_("config", "user.name", "Fixture")
    git_("config", "user.email", "fixture@localhost")
    git_("config", "core.hooksPath", os.devnull)
    row = {"run_id": "old", "status": "invalid", "openspec_change_id": "pilot",
           "last_verified_progress": "missing controls", "next_action": "verify input",
           "manifest_path": "experiment_logs/old/manifest.json"}
    manifest = tmp_path / row["manifest_path"]
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(row))
    plan = {"experiment_id": "pilot", "openspec_change_id": "pilot", "execution_authorized": False,
            "status": "superseded", "plan_path": "openspec/changes/pilot/"}
    page(tmp_path, "ACTIVE_PLAN", {"primary_experiment": "pilot", "experiments": [plan]})
    page(tmp_path, "PROGRESS", {"runs": [row], "active_run": "none"})
    page(tmp_path, "CURRENT", {"active_change": "pilot"})
    git_("add", ".")
    assert guard().returncode == 0
    archive_log = tmp_path / "experiment_logs/experiment.md"
    archive_log.write_text("<!-- exp-entry:legacy-absent -->\n")
    decision = tmp_path / "docs/adr/failure.md"
    decision.parent.mkdir(parents=True)
    decision.write_text("Partial calibration result\n")
    git_("add", str(archive_log), str(decision))
    git_("commit", "-qm", "fixture")
    archive_log.write_text("")
    decision.write_text("[Original run](../../experiment_logs/missing/report.md)\n")
    git_("add", str(archive_log), str(decision))
    rejected = guard()
    assert rejected.returncode and "legacy-absent" in rejected.stderr and "staged evidence link missing" in rejected.stderr
    git_("restore", "--staged", "--worktree", str(archive_log), str(decision))
    update = {**row, "last_verified_progress": "invalid technical run; calibration artifact recovered"}
    manifest.write_text(json.dumps(update))
    git_("add", str(manifest))
    page(tmp_path, "PROGRESS", {"runs": [update], "active_run": "none"})
    assert "update last_verified_progress" in guard().stderr
    git_("add", "docs/research/PROGRESS.md")
    assert guard().returncode == 0
    git_("commit", "-qm", "updated checkpoint")
    page(tmp_path, "PROGRESS", {"runs": [], "active_run": "none"})
    page(tmp_path, "ACTIVE_PLAN", {"experiments": [], "primary_experiment": "none"})
    git_("add", ".")
    assert "disappeared" in guard().stderr
    archive = tmp_path / "docs/research/ARCHIVE.md"
    archive.write_text("```yaml\n" + yaml.safe_dump({"experiments": [plan]}) + "```\n\n```yaml\n" + yaml.safe_dump({"runs": [update]}) + "```\n")
    git_("add", str(archive))
    assert guard().returncode == 0
    out = subprocess.check_output([sys.executable, CONTEXT, "--root", tmp_path, "--experiment", "pilot"], text=True)
    assert "invalid" in out and "calibration artifact recovered" in out
    git_("commit", "-qm", "archive")
    git_("rm", str(manifest))
    assert "missing staged manifest" in guard().stderr


@pytest.fixture
def hook(tmp_path, monkeypatch):
    """Point the hook at a throwaway experiment_logs/ so it never touches real results."""
    logs = tmp_path / "experiment_logs"
    for name, value in (("ROOT", tmp_path), ("EXP_ROOT", logs), ("EXP_MD", logs / "experiment.md"),
                        ("UNLOADED", logs / "unloaded"), ("STATE_PATH", logs / ".experiment_index.json")):
        monkeypatch.setattr(log_hook, name, value)
    monkeypatch.setattr(log_hook, "code_changes", lambda: [])
    monkeypatch.delenv("EXPERIMENT_REASON", raising=False)
    for name in ("CLAUDE_TRANSCRIPT_PATH", "CODEX_TRANSCRIPT_PATH", "AGENT_TRANSCRIPT_PATH", "CODEX_THREAD_ID", "CODEX_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    return logs


def test_hook_indexes_runs_without_touching_them_and_keeps_first_provenance(hook):
    run = hook / "20260105_scale_ablation"
    run.mkdir(parents=True)
    (run / "manifest.json").write_text(json.dumps({"experiment_id": "scale-ablation", "openspec_change_id": "scale-ablation",
                                                    "status": "running", "last_verified_progress": "5/20 seeds"}), encoding="utf-8")
    (hook / "loose notes").mkdir()  # an oddly named folder is indexed where it is, never renamed
    assert log_hook.run_once("claude", {"transcript_path": "/sessions/first.jsonl"}) == 2
    index = (hook / "experiment.md").read_text(encoding="utf-8")
    assert "### 20260105 · `experiment_logs/20260105_scale_ablation`" in index
    assert "experiment_id=`scale-ablation`" in index and "status=`running`" in index and "5/20 seeds" in index
    assert "/sessions/first.jsonl" in index and "未找到 manifest" in index
    assert (hook / "loose notes").is_dir() and sorted(p.name for p in hook.iterdir() if p.is_dir()) == [
        "20260105_scale_ablation", "loose notes", "unloaded"]
    assert log_hook.run_once("claude", {}) == 0  # nothing changed: no rewrite

    (run / "report.md").write_text("# Report\n\nObserved difference 0.14 with interval [0.11, 0.17].\n", encoding="utf-8")
    (run / "manifest.json").write_text(json.dumps({"experiment_id": "scale-ablation", "status": "completed"}), encoding="utf-8")
    assert log_hook.run_once("codex", {"transcript_path": "/sessions/second.jsonl"}) == 1
    index = (hook / "experiment.md").read_text(encoding="utf-8")
    assert index.count("<!-- exp-entry:experiment_logs/20260105_scale_ablation -->") == 1
    assert "status=`completed`" in index and "Observed difference 0.14" in index
    # the session that re-scanned the run does not become its origin
    assert "/sessions/first.jsonl" in index and "/sessions/second.jsonl" not in index and "agent: `claude`" in index


def test_hook_repairs_duplicates_and_keeps_entries_for_absent_directories(hook):
    hook.mkdir()
    old = "### 20200101 · `experiment_logs/old`\n<!-- exp-entry:experiment_logs/old -->\n- **记录时间**: 2020\n- **实验缘由/对话记录**: original conversation\n\n"
    (hook / "experiment.md").write_text(f"# Index\n\nHand-written note.\n\n{log_hook.START_MARKER}\n\n{old}{old}{log_hook.END_MARKER}\n", encoding="utf-8")
    assert log_hook.run_once("test", {}) == 0
    index = (hook / "experiment.md").read_text(encoding="utf-8")
    assert index.count("exp-entry:experiment_logs/old") == 1 and "original conversation" in index
    assert index.startswith("# Index\n\nHand-written note.")
    refreshed = old.replace("2020\n", "2026\n").replace("original conversation", "rescan") + "updated result\n"
    log_hook.upsert_entries([("experiment_logs/old", refreshed)])
    body = (hook / "experiment.md").read_text(encoding="utf-8")
    assert "original conversation" in body and "updated result" in body and "**记录时间**: 2020" in body and "rescan" not in body


def test_hook_parks_the_entry_when_the_index_cannot_be_written(hook, monkeypatch):
    (hook / "20260106_probe").mkdir(parents=True)

    def broken(entries):
        raise OSError("disk full")

    monkeypatch.setattr(log_hook, "upsert_entries", broken)
    assert log_hook.run_once("claude", {}) == -1
    parked = list((hook / "unloaded").glob("*append_failed.md"))
    assert len(parked) == 1 and "20260106_probe" in parked[0].read_text(encoding="utf-8") and "disk full" in parked[0].read_text(encoding="utf-8")
