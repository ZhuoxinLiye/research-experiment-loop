"""The worked example is the integration test: one experiment through the whole loop in a fresh project."""
import json
import shutil
import subprocess
import sys

import pytest
import yaml

from check_research_docs import archive_records
from conftest import REPO, run_script

EXAMPLE = REPO / "examples/toy-standardization/run_example.py"
CHANGE = "toy-standardization"


@pytest.fixture(scope="module")
def finished(tmp_path_factory):
    root = tmp_path_factory.mktemp("example") / "project"
    done = subprocess.run([sys.executable, str(EXAMPLE), "--workdir", str(root)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return root, done.stdout


def test_the_loop_refuses_every_early_start_and_detects_a_protocol_edit(finished):
    _, log = finished
    assert "刚生成的模板不能通过检查" in log
    assert "此时尝试启动运行 → ERROR: toy-standardization: the protocol is not frozen" in log
    assert "冻结时不说明文献依据 → ERROR: toy-standardization: this project keeps the literature gate" in log
    assert "冻结后改阈值 → ERROR: toy-standardization: frozen protocol hash mismatch" in log
    assert "冻结了但没有授权，尝试启动运行 → ERROR: toy-standardization: execution is not authorized" in log
    assert log.count("research documents and history: OK") == 6 and log.count("PASS") == 6
    # every state change is a command that re-checked the documents; the run was started under supervision
    assert log.count("documents: OK") == 6 and "running as process" in log
    assert "下一个会话开头会看到 → 1. 计划 toy-standardization 的运行都已结束（completed 1），计划仍记为 active" in log
    assert "收尾检查 → 需要处理  无" in log


def test_the_finished_project_is_consistent_and_traceable(finished):
    root, _ = finished
    assert run_script(root, "scripts/ops/check_research_docs.py").returncode == 0
    archive = archive_records((root / "docs/research/ARCHIVE.md").read_text(encoding="utf-8"))
    plan, run = archive["experiments"][0], archive["runs"][0]
    assert plan["status"] == "completed" and plan["reproducibility_level"] == "R1" and plan["execution_authorized"] is True
    for key in ("findings_path", "reproducibility_path", "plan_path"):
        assert (root / plan[key]).exists()
    assert plan["direction_change"] is True  # the first design of a direction: surveyed, or skipped by the user's decision
    for reference in (plan["design_decision_ref"], plan["execution_decision_ref"], plan["literature_skip_ref"]):
        path, _, anchor = reference.partition("#")
        assert f"## {anchor}" in (root / path).read_text(encoding="utf-8")
    manifest = json.loads((root / run["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["status"] == "completed" and manifest["git_dirty"] is False and manifest["protocol_sha256"] == plan["protocol_sha256"]
    assert manifest["execution_decision_ref"] == plan["execution_decision_ref"] and manifest["reproducibility_level"] == "R1"
    assert manifest["exit_code"] == 0 and manifest["ended_at"] >= manifest["started_at"]
    log = (root / run["manifest_path"]).parent / "logs/driver.log"
    assert "recorded as completed; documents: OK" in log.read_text(encoding="utf-8")
    commits = subprocess.check_output(["git", "log", "--format=%H"], cwd=root, text=True).split()
    assert len(commits) == 3 and manifest["git_commit"] == commits[1]  # the run is anchored to the freeze commit
    assert subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True) == ""
    current = yaml.safe_load((root / "docs/research/CURRENT.md").read_text(encoding="utf-8").split("---")[1])
    assert current["status"] == "no_active_plan" and current["active_changes"] == []
    design = (root / plan["plan_path"] / "design.md").read_text(encoding="utf-8")
    assert "文献未核查" in design and "{{DATE}}" not in design
    context = run_script(root, "scripts/ops/research_context.py", "--history", "toy_standardization")
    assert context.returncode == 0 and "completed" in context.stdout


def test_the_result_follows_the_preregistered_rule_and_survives_recomputation(finished):
    root, _ = finished
    run = next((root / "experiment_logs").iterdir())
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    review = json.loads((run / "reproducibility.json").read_text(encoding="utf-8"))
    main_setting, control = summary["settings"]["anisotropic"], summary["settings"]["isotropic"]
    assert summary["rows"] == 80 and main_setting["n_seeds"] == control["n_seeds"] == 20
    assert main_setting["ci_low"] > 0.02 and abs(control["mean_difference"]) < 0.02 and summary["verdict"] == "supported"
    assert review["result"] == "passed" and review["branch"] == "supported" and review["largest_absolute_difference"] <= 1e-12
    assert all(item["passed"] for item in review["checks"]) and len(review["checks"]) == 17
    claims = (root / "docs/research/CLAIMS.md").read_text(encoding="utf-8")
    assert "status: supported" in claims and "forbidden_overclaim" in claims
    report = (run / "report.md").read_text(encoding="utf-8")
    assert f"{main_setting['mean_difference']:.4f}" in report and "文献未核查" in report


def test_recomputation_is_not_a_formality(finished, tmp_path):
    """Change one saved prediction: the independent recompute must notice that the reported numbers no longer follow."""
    root, _ = finished
    copy = tmp_path / "copy"
    shutil.copytree(root, copy, symlinks=True)
    run = next((copy / "experiment_logs").iterdir())
    rows = (run / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
    first = json.loads(rows[0])
    first["predictions"] = ("1" if first["predictions"][0] == "0" else "0") + first["predictions"][1:]
    (run / "predictions.jsonl").write_text("\n".join([json.dumps(first), *rows[1:]]) + "\n", encoding="utf-8")
    done = run_script(copy, "src/recompute.py", "--run", run.relative_to(copy))
    assert done.returncode == 1 and "failed" in done.stdout
    review = json.loads((run / "reproducibility.json").read_text(encoding="utf-8"))
    assert review["result"] == "failed" and any(not item["passed"] for item in review["checks"])
    # dropping a row is caught as an integrity failure, not averaged away
    (run / "predictions.jsonl").write_text("\n".join(rows[1:]) + "\n", encoding="utf-8")
    done = run_script(copy, "src/recompute.py", "--run", run.relative_to(copy))
    assert done.returncode == 1 and "branch invalid" in done.stdout and "Traceback" not in done.stderr
    review = json.loads((run / "reproducibility.json").read_text(encoding="utf-8"))
    assert review["result"] == "failed" and review["branch"] == "invalid" and review["input"]["rows"] == 79


def test_a_runner_cannot_continue_after_its_code_changes(finished, tmp_path):
    root, _ = finished
    copy = tmp_path / "copy"
    shutil.copytree(root, copy, symlinks=True)
    run = next((copy / "experiment_logs").iterdir()).relative_to(copy)
    runner = copy / "src/toy_experiment.py"
    runner.write_text(runner.read_text(encoding="utf-8").replace("x[0] += shift * label", "x[0] += 2 * shift * label"), encoding="utf-8")
    done = run_script(copy, "src/toy_experiment.py", "--run", run)
    assert done.returncode != 0 and "source drift: src/toy_experiment.py" in done.stderr


@pytest.mark.skipif(shutil.which("openspec") is None, reason="the OpenSpec CLI is not installed")
def test_a_plain_registration_is_a_valid_openspec_change(finished):
    root, _ = finished
    done = subprocess.run(["openspec", "validate", CHANGE, "--type", "change", "--strict", "--no-interactive"],
                          cwd=root, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120,
                          env={**__import__("os").environ, "OPENSPEC_TELEMETRY": "0"})
    assert done.returncode == 0, done.stdout + done.stderr
