"""One command per event: the pages stay in step, a bad change is put back, finished work leaves the live pages."""
import json
import subprocess
import sys

import pytest
import yaml

import research_run_support as support
import research_state as state
from check_research_docs import archive_records, check
from conftest import git, run_script, write_change

CHANGE = "scale-ablation"
RUN = "experiment_logs/20260105_scale_ablation"
DECISIONS = "docs/research/decisions.md"
CONFIG = {"data_revision": "toy-v1", "seed": 0}


def front(root, name):
    return yaml.safe_load((root / "docs/research" / f"{name}.md").read_text(encoding="utf-8").split("---")[1])


def command(root, *args, expect=0):
    done = run_script(root, "scripts/ops/research_state.py", *args)
    assert done.returncode == expect, done.stdout + done.stderr
    return done.stdout + done.stderr


@pytest.fixture
def registered(initialized):
    """An initialized project with one filled registration, a runner and the user's decisions on file."""
    root = initialized
    write_change(root, CHANGE)
    (root / "src").mkdir()
    (root / "src/runner.py").write_text("print('measure')\n", encoding="utf-8")
    (root / DECISIONS).write_text("# 决定记录\n\n## 设计确认\n\n用户 2026-01-05：设计可以。\n\n## 执行授权\n\n用户 2026-01-05：可以跑一次。\n"
                                  "\n## 跳过文献\n\n用户 2026-01-05：这个方向先不查文献。\n", encoding="utf-8")
    # what the direction rests on is said once; the plans below continue it (tests/test_literature_gate.py covers the gate itself)
    command(root, "direction", "--literature-skipped", DECISIONS + "#跳过文献")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "register")
    return root


def freeze_and_authorize(root, experiment=CHANGE):
    command(root, "add", experiment)
    command(root, "freeze", experiment, "--decision", DECISIONS + "#设计确认", "--same-direction-as", "DIRECTION")
    command(root, "authorize", experiment, "--decision", DECISIONS + "#执行授权")


def test_one_command_per_event_keeps_every_page_in_step(registered):
    root = registered
    out = command(root, "add", CHANGE, "--next", "等待用户确认设计")
    assert "indexed as design_only; execution is not authorized" in out and "documents: OK" in out
    plan = front(root, "ACTIVE_PLAN")["experiments"][0]
    assert plan["openspec_validation"] == "passed" and plan["execution_authorized"] is False and plan["protocol_sha256"] == "none"
    current = front(root, "CURRENT")
    assert (current["status"], current["active_change"], current["active_changes"]) == ("planning", CHANGE, [CHANGE])
    assert current["current_plan"] == f"docs/research/ACTIVE_PLAN.md#{CHANGE}" and current["current_next_action"] == "等待用户确认设计"
    assert check(root)[0] == []

    # freezing and authorizing are two events, each needing the file that holds the user's words
    assert "is not a file with content" in command(root, "freeze", CHANGE, "--decision", "docs/research/nowhere.md",
                                                   "--same-direction-as", "DIRECTION", expect=1)
    assert "frozen first" in command(root, "authorize", CHANGE, "--decision", DECISIONS, expect=1)
    out = command(root, "freeze", CHANGE, "--decision", DECISIONS + "#设计确认", "--same-direction-as", "DIRECTION")
    assert "execution is not authorized" in out
    plan = front(root, "ACTIVE_PLAN")["experiments"][0]
    assert plan["status"] == "frozen" and plan["protocol_sha256"] == state.protocol_digest(root / "openspec/changes" / CHANGE)
    assert plan["direction_change"] is False and plan["continues_direction_of"] == "DIRECTION"
    assert front(root, "CURRENT")["status"] == "frozen" and check(root)[0] == []
    with pytest.raises(PermissionError, match="execution is not authorized"):
        support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=root)
    assert "already frozen" in command(root, "freeze", CHANGE, "--decision", DECISIONS, "--same-direction-as", "DIRECTION", expect=1)
    command(root, "authorize", CHANGE, "--decision", DECISIONS + "#执行授权")
    assert check(root)[0] == []

    # the run helper keeps the pages in step from here: nobody edits a status by hand
    support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=root)
    progress = front(root, "PROGRESS")
    assert (progress["active_run"], progress["status"]) == ("20260105_scale_ablation", "preflight")
    assert front(root, "ACTIVE_PLAN")["status"] == "frozen" and check(root)[0] == []
    support.checkpoint(RUN, "running", "0/20 seeds", "等运行结束", root=root, **support.start_fields())
    assert front(root, "ACTIVE_PLAN")["experiments"][0]["status"] == "active"
    current = front(root, "CURRENT")
    assert current["status"] == "running" and current["current_next_action"] == "等运行结束"
    assert check(root)[0] == []
    assert "runs still open" in command(root, "complete", CHANGE, "--findings", DECISIONS, "--reproducibility", DECISIONS,
                                        "--level", "R1", expect=1)
    support.checkpoint(RUN, "completed", "20/20 seeds", "独立重算", root=root)
    assert front(root, "CURRENT")["current_next_action"] == "独立重算" and check(root)[0] == []

    for name in ("report.md", "reproducibility.md"):
        (root / RUN / name).write_text("# 记录\n\n内容。\n", encoding="utf-8")
    assert "below the project's minimum R1" in command(root, "complete", CHANGE, "--findings", RUN + "/report.md",
                                                        "--reproducibility", RUN + "/reproducibility.md", "--level", "R0", expect=1)
    out = command(root, "complete", CHANGE, "--findings", RUN + "/report.md", "--reproducibility", RUN + "/reproducibility.md",
                  "--level", "R1")
    assert "next action on record: 独立重算" in out  # the command cannot know the new next action, so it shows the one on record
    assert front(root, "CURRENT")["status"] == "reviewing" and check(root)[0] == []

    out = command(root, "archive", CHANGE, "--next", "由用户决定下一个问题")
    assert "archived with 1 run record(s)" in out
    index, progress, current = (front(root, name) for name in ("ACTIVE_PLAN", "PROGRESS", "CURRENT"))
    assert index["experiments"] == [] and index["status"] == "no_active_plan" and index["primary_experiment"] == "none"
    assert progress["runs"] == [] and progress["active_run"] == "none" and progress["status"] == "not_started"
    assert (current["status"], current["active_change"], current["active_changes"], current["current_plan"]) == (
        "no_active_plan", "none", [], "none")
    archive = archive_records((root / "docs/research/ARCHIVE.md").read_text(encoding="utf-8"))
    assert [plan["experiment_id"] for plan in archive["experiments"]] == [CHANGE]
    assert [run["run_id"] for run in archive["runs"]] == ["20260105_scale_ablation"]
    assert check(root)[0] == []
    brief = run_script(root, "scripts/ops/research_context.py", "--experiment", CHANGE).stdout
    assert "历史计划  scale-ablation  (completed)" in brief and "20/20 seeds" in brief


def test_a_change_that_would_break_the_documents_is_put_back(registered):
    root = registered
    freeze_and_authorize(root)
    support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=root)
    support.checkpoint(RUN, "completed", "done", "review", root=root)
    for name in ("report.md", "reproducibility.md"):
        (root / RUN / name).write_text("x\n", encoding="utf-8")
    command(root, "complete", CHANGE, "--findings", RUN + "/report.md", "--reproducibility", RUN + "/reproducibility.md", "--level", "R1")
    command(root, "archive", CHANGE)
    # indexing a plan under an id the archive already holds would create a duplicate: refused, nothing written
    (root / "docs/research/draft.md").write_text("草稿。\n", encoding="utf-8")
    pages = {name: (root / "docs/research" / f"{name}.md").read_bytes() for name in ("CURRENT", "ACTIVE_PLAN", "PROGRESS", "ARCHIVE")}
    out = command(root, "add", CHANGE, "--draft", "docs/research/draft.md", expect=1)
    assert "not applied" in out and "duplicate/missing historical experiment ID" in out
    assert pages == {name: (root / "docs/research" / f"{name}.md").read_bytes() for name in pages}

    # a problem the project already had does not stop an unrelated change; it is counted, not hidden
    claims = root / "docs/research/CLAIMS.md"
    claims.write_text(claims.read_text(encoding="utf-8") + "\n见[旧报告](../../experiment_logs/missing/report.md)。\n", encoding="utf-8")
    out = command(root, "next", "修复主张页里的失效链接")
    assert "1 earlier problem(s) remain" in out and front(root, "CURRENT")["current_next_action"] == "修复主张页里的失效链接"


def test_sync_repairs_hand_edits_and_only_reports_in_check_mode(registered):
    root = registered
    command(root, "add", CHANGE)
    assert "derived fields: in step" in command(root, "sync", "--check")
    current = root / "docs/research/CURRENT.md"
    current.write_text(current.read_text(encoding="utf-8").replace("status: planning", "status: running")
                       .replace(f"active_change: {CHANGE}", "active_change: something-else"), encoding="utf-8")
    assert len(check(root)[0]) == 2
    before = current.read_bytes()
    out = command(root, "sync", "--check", expect=1)
    assert "CURRENT.status: running -> planning" in out and "CURRENT.active_change: something-else -> scale-ablation" in out
    assert current.read_bytes() == before
    out = command(root, "sync")
    assert "summary fields brought in step: 2 (CURRENT.status: running -> planning)" in out and check(root)[0] == []
    # remarks someone left in the YAML block do not survive a rewrite, and the command says so, once
    current.write_text(current.read_text(encoding="utf-8").replace("status: planning", "# 手写的备注\nstatus: planning"), encoding="utf-8")
    assert "note: 1 comment line(s) in the YAML at the top of docs/research/CURRENT.md were not kept" in command(root, "next", "先确认设计")
    assert "comment line" not in command(root, "next", "再确认一次")
    body = "\n# 当前状态\n\n手写的一段判断，脚本不碰。\n"
    current.write_text(current.read_text(encoding="utf-8").split("---", 2)[0] + "---" + current.read_text(encoding="utf-8").split("---", 2)[1]
                       + "---" + body, encoding="utf-8")
    command(root, "next", "换一个下一步")
    assert current.read_text(encoding="utf-8").endswith(body)  # only the frontmatter is machine-written


def test_focus_block_and_several_plans(registered):
    root = registered
    write_change(root, "second-plan")
    command(root, "add", CHANGE)
    command(root, "add", "second-plan", "--status", "openspec_validated")
    index = front(root, "ACTIVE_PLAN")
    assert index["primary_experiment"] == CHANGE and index["active_experiment_count"] == 2
    assert front(root, "CURRENT")["active_changes"] == [CHANGE, "second-plan"] == front(root, "PROGRESS")["active_changes"]
    assert "not in the plan index" in command(root, "focus", "missing-plan", expect=1)
    command(root, "focus", "second-plan")
    assert front(root, "ACTIVE_PLAN")["status"] == "openspec_validated" and front(root, "CURRENT")["active_change"] == "second-plan"
    plans = run_script(root, "scripts/ops/research_context.py", "--plans").stdout.splitlines()
    assert plans == ["  scale-ablation  (design_only)  未授权  无运行", "* second-plan  (openspec_validated)  未授权  无运行"]

    command(root, "block", "等 GPU 空出来")
    current = front(root, "CURRENT")
    assert current["status"] == "blocked" and current["blocked_by"] == "等 GPU 空出来" and check(root)[0] == []
    command(root, "unblock")
    assert front(root, "CURRENT")["status"] == "planning" and front(root, "CURRENT")["blocked_by"] == "none"

    # closing the primary plan and archiving it hands the focus to the plan that most needs work
    assert "--note" in command(root, "close", "second-plan", "--as", "abandoned", "--note", " ", expect=1)
    command(root, "close", "second-plan", "--as", "abandoned", "--note", "问题被 scale-ablation 覆盖")
    assert "second-plan: archived with 0 run record(s)" in command(root, "archive", "--finished")
    index = front(root, "ACTIVE_PLAN")
    assert index["primary_experiment"] == CHANGE and [plan["experiment_id"] for plan in index["experiments"]] == [CHANGE]
    assert "only completed, superseded or abandoned plans are archived" in command(root, "archive", CHANGE, expect=1)
    assert check(root)[0] == []


def test_a_blocked_primary_run_blocks_the_front_page_until_it_goes_on(registered):
    root = registered
    freeze_and_authorize(root)
    support.initialize(RUN, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=root)
    support.checkpoint(RUN, "blocked", "GPU 0 被别的任务占用", "等它空出来再试跑", root=root)
    current = front(root, "CURRENT")
    assert current["status"] == "blocked" and current["blocked_by"] == "run 20260105_scale_ablation: GPU 0 被别的任务占用"
    assert check(root)[0] == []
    support.checkpoint(RUN, "running", "0/20", "等运行结束", root=root, **support.start_fields())
    current = front(root, "CURRENT")
    assert current["status"] == "running" and current["blocked_by"] == "none" and check(root)[0] == []


def test_a_draft_is_indexed_then_registered_and_an_amendment_keeps_the_old_hash(registered):
    root = registered
    (root / "docs/research/draft.md").write_text("草稿：还有两个取舍没定。\n", encoding="utf-8")
    command(root, "add", "ablation", "--draft", "docs/research/draft.md")
    plan = front(root, "ACTIVE_PLAN")["experiments"][0]
    assert (plan["status"], plan["openspec_change_id"], plan["plan_path"]) == ("draft", "none", "docs/research/draft.md")
    assert front(root, "CURRENT")["active_changes"] == [] and check(root)[0] == []
    assert "can only be draft or grilling" in command(root, "stage", "ablation", "design_only", expect=1)
    command(root, "stage", "ablation", "design_only", "--change", CHANGE)
    plan = front(root, "ACTIVE_PLAN")["experiments"][0]
    assert plan["openspec_change_id"] == CHANGE and plan["plan_path"] == f"openspec/changes/{CHANGE}"
    command(root, "freeze", "ablation", "--decision", DECISIONS, "--same-direction-as", "DIRECTION")
    assert "does not go back to a design state" in command(root, "stage", "ablation", "design_only", expect=1)
    first = front(root, "ACTIVE_PLAN")["experiments"][0]["protocol_sha256"]
    assert "nothing to amend" in command(root, "amend", "ablation", "--decision", DECISIONS, expect=1)

    design = root / "openspec/changes" / CHANGE / "design.md"
    design.write_text(design.read_text(encoding="utf-8") + "\nThe interval uses 5000 resamples.\n", encoding="utf-8")
    assert "frozen protocol hash mismatch" in "\n".join(check(root)[0])
    assert "differ from the frozen hash" in command(root, "authorize", "ablation", "--decision", DECISIONS, expect=1)
    command(root, "amend", "ablation", "--decision", DECISIONS + "#设计确认")
    plan = front(root, "ACTIVE_PLAN")["experiments"][0]
    assert plan["prior_protocol_sha256s"] == [first] and plan["protocol_sha256"] != first
    assert plan["amendment_decision_refs"] == [DECISIONS + "#设计确认"] and check(root)[0] == []


def test_archive_appends_without_rewriting_what_is_there_and_names_what_still_mentions_it(registered):
    root = registered
    old = ("# 归档\n\n手写的说明。\n\n```yaml\nexperiments:\n  # 最早的一次试验\n  - experiment_id: pilot\n    status: abandoned\n"
           "    openspec_change_id: none\n    plan_path: docs/research/decisions.md\n```\n\n旧运行：\n\n```yaml\nruns: []\n```\n\n尾注。\n")
    (root / "docs/research/ARCHIVE.md").write_text(old, encoding="utf-8")
    command(root, "add", CHANGE)
    current = root / "docs/research/CURRENT.md"
    current.write_text(current.read_text(encoding="utf-8") + "\n## 进展\n\nscale-ablation 的设计还差统计一节。\n", encoding="utf-8")
    command(root, "close", CHANGE, "--as", "superseded", "--note", "被更小的切片替代")
    out = command(root, "archive", CHANGE)
    assert "the live pages still name what was archived" in out and "docs/research/CURRENT.md:" in out
    text = (root / "docs/research/ARCHIVE.md").read_text(encoding="utf-8")
    assert text.startswith(old[:old.index("```\n\n旧运行")]) and text.endswith("```yaml\nruns: []\n```\n\n尾注。\n")
    assert "  # 最早的一次试验\n  - experiment_id: pilot" in text and "  - experiment_id: scale-ablation\n    status: superseded" in text
    records = archive_records(text)
    assert [plan["experiment_id"] for plan in records["experiments"]] == ["pilot", CHANGE] and records["runs"] == []
    assert records["experiments"][1]["closure_note"] == "被更小的切片替代" and check(root)[0] == []


def test_rotate_moves_old_prose_aside_and_keeps_its_links_working(registered):
    root = registered
    current = root / "docs/research/CURRENT.md"
    body = ("\n# 当前状态\n\n" + "2026-01-03 的旧记录：见[计划索引](ACTIVE_PLAN.md)和[决定](decisions.md#设计确认)，外链 [x](https://example.org/a.md)。\n\n"
            "```text\n代码块里的 [链接](ACTIVE_PLAN.md) 不改\n```\n\n" + "回声定位阈值的历史讨论。\n" * 400)
    head = current.read_text(encoding="utf-8").split("---", 2)
    current.write_text("---" + head[1] + "---" + body, encoding="utf-8")
    notes = "\n".join(check(root)[1])
    assert "docs/research/CURRENT.md: " in notes and "research_state.py rotate CURRENT" in notes
    pending = run_script(root, "scripts/ops/research_context.py", "--pending")
    assert pending.returncode == 1 and "CURRENT.md 的正文有" in pending.stdout and "rotate CURRENT" in pending.stdout

    out = command(root, "rotate", "current")
    snapshot = next((root / "docs/research/history").glob("CURRENT-*.md"))
    assert snapshot.name in out and "documents: OK" in out
    moved = snapshot.read_text(encoding="utf-8")
    assert "[计划索引](../ACTIVE_PLAN.md)" in moved and "[决定](../decisions.md#设计确认)" in moved and "(https://example.org/a.md)" in moved
    assert "代码块里的 [链接](ACTIVE_PLAN.md) 不改" in moved
    page = current.read_text(encoding="utf-8")
    assert f"history/{snapshot.name}" in page and "回声定位阈值" not in page and page.count("\n") < 20
    assert check(root)[0] == [] and "CURRENT.md" not in "\n".join(check(root)[1])
    assert run_script(root, "scripts/ops/research_context.py", "--pending").returncode == 0
    found = run_script(root, "scripts/ops/research_context.py", "--history", "回声定位").stdout
    assert f"docs/research/history/{snapshot.name}:" in found
    command(root, "rotate", "CURRENT")  # a second snapshot on the same day gets its own name
    assert len(list((root / "docs/research/history").glob("CURRENT-*.md"))) == 2
    assert "rotate takes one of" in command(root, "rotate", "CLAIMS", expect=1)


def test_checkpoints_from_parallel_runners_do_not_lose_each_other(registered):
    root = registered
    freeze_and_authorize(root)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "authorize")
    runs = [f"experiment_logs/run_{number}" for number in range(6)]
    for run in runs:
        support.initialize(run, CHANGE, CONFIG, ["src/runner.py"], ["python3", "src/runner.py"], root=root)
    workers = [subprocess.Popen([sys.executable, str(root / "scripts/ops/research_run_support.py"), "checkpoint", "--run", run,
                                 "--status", "checkpointed", "--progress", f"{run} half way", "--next", "resume"],
                                cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for run in runs for _ in range(3)]
    assert all(worker.wait() == 0 for worker in workers), [worker.stderr.read() for worker in workers]
    recorded = {run["run_id"]: run["status"] for run in front(root, "PROGRESS")["runs"]}
    assert recorded == {f"run_{number}": "checkpointed" for number in range(6)}
    assert front(root, "ACTIVE_PLAN")["experiments"][0]["status"] == "active" and check(root)[0] == []
    assert json.loads((root / runs[0] / "manifest.json").read_text(encoding="utf-8"))["status"] == "checkpointed"
