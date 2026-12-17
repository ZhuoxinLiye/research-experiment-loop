"""Behavioral counterexamples for the research handoff contract."""
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts/ops/validate_research_loop.py"
SPEC = importlib.util.spec_from_file_location("research_loop_validator", MODULE_PATH)
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)


class ResearchLoopValidationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="research-loop-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.change = "offline-diagnostic"
        self.plan = {
            "experiment_id": self.change, "status": "design_only",
            "openspec_change_id": self.change, "execution_authorized": False,
            "plan_path": f"openspec/changes/{self.change}",
        }
        self.current = {
            "status": "planning", "last_updated": "2026-09-08",
            "active_change": self.change, "active_changes": [self.change],
            "current_plan": "docs/research/ACTIVE_PLAN.md",
            "current_next_action": "Resolve the remaining statistical decisions",
            "blocked_by": "none",
        }
        self.index = {
            "status": "design_only", "last_updated": "2026-09-08",
            "primary_experiment": self.change, "active_experiment_count": 1,
            "experiments": [self.plan],
        }
        self.progress = {
            "status": "not_started", "last_updated": "2026-09-08",
            "active_change": self.change, "active_changes": [self.change],
            "active_run": "none", "runs": [],
        }
        for suffix in validator.SKILLS:
            name = f"research-experiment-{suffix}"
            self.write_frontmatter(f".agents/skills/{name}/SKILL.md", {"name": name, "description": "Fixture skill"})
        for name in validator.WORKFLOW_FILES:
            self.write(name, "Fixture workflow dependency\n")
        self.write_frontmatter("docs/research/DIRECTION.md", {
            "status": "active", "last_updated": "2026-09-08",
            "research_question": "Fixture question", "paper_position": "Bounded evidence",
        })
        self.write_frontmatter("docs/research/CLAIMS.md", {"last_updated": "2026-09-08"})
        self.make_change(self.change)
        self.flush()

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    def write_frontmatter(self, name, data):
        self.write(name, "---\n" + yaml.safe_dump(data) + "---\n# Fixture\n")

    def make_change(self, change):
        for filename in ("proposal.md", "design.md", "tasks.md", "specs/audit/spec.md"):
            self.write(f"openspec/changes/{change}/{filename}", "Fixture contract\n")

    def flush(self):
        for name, data in (("CURRENT", self.current), ("ACTIVE_PLAN", self.index), ("PROGRESS", self.progress)):
            self.write_frontmatter(f"docs/research/{name}.md", data)

    def errors(self):
        return validator.validate(self.root, check_openspec=False)[0]

    def start_run(self, dirty=False):
        self.plan.update(status="active", execution_authorized=True, design_confirmed=True,
                         protocol_frozen=True, design_decision_ref=f"openspec/changes/{self.change}/design.md",
                         execution_decision_ref=f"openspec/changes/{self.change}/design.md",
                         protocol_sha256=validator.protocol_digest(self.root / "openspec/changes" / self.change))
        self.index["status"] = "active"
        self.current["status"] = "running"
        self.run = {
            "run_id": "run-a", "openspec_change_id": self.change,
            "status": "running", "manifest_path": "runs/run-a/manifest.yaml",
            "next_action": "Check process output",
        }
        self.progress.update(status="running", active_run="run-a", runs=[self.run])
        self.manifest = {
            "run_id": "run-a", "openspec_change_id": self.change,
            "experiment_id": self.change, "status": "running",
            "git_commit": "a" * 40, "branch": "fixture", "git_dirty": dirty,
            "config_hash": "b" * 64, "data_revision": "c" * 64,
            "env_lock": "env.lock", "server_id": "fixture-host", "gpu_info": "cpu",
            "seed": 0, "command": "python audit.py", "cwd": "/fixture",
            "log_path": "runs/run-a/log.txt", "artifact_path": "runs/run-a/output",
            "pid": 123, "started_at": "2026-09-08T12:00:00Z",
            "protocol_sha256": self.plan["protocol_sha256"],
        }
        self.write_manifest()
        self.flush()

    def write_manifest(self):
        self.write("runs/run-a/manifest.yaml", yaml.safe_dump(self.manifest))

    def test_registered_design_needs_no_execution_authorization(self):
        self.assertEqual(self.errors(), [])

    def test_unregistered_grill_draft_is_recoverable(self):
        self.write("docs/draft.md", "Unresolved hypothesis and user questions\n")
        self.plan.update(status="grilling", openspec_change_id="none", plan_path="docs/draft.md")
        self.index["status"] = "grilling"
        self.current.update(active_change="none", active_changes=[])
        self.progress.update(active_change="none", active_changes=[])
        self.flush()
        self.assertEqual(self.errors(), [])

    def test_protocol_can_be_frozen_without_run_authorization(self):
        self.plan.update(status="frozen", design_confirmed=True, protocol_frozen=True,
                         design_decision_ref=f"openspec/changes/{self.change}/design.md",
                         protocol_sha256=validator.protocol_digest(self.root / "openspec/changes" / self.change))
        self.index["status"] = "frozen"
        self.current["status"] = "frozen"
        self.flush()
        self.assertEqual(self.errors(), [])

    def test_protocol_edit_invalidates_freeze(self):
        self.start_run()
        self.write(f"openspec/changes/{self.change}/design.md", "Changed statistical unit\n")
        self.assertIn("frozen protocol hash mismatch", "\n".join(self.errors()))

    def test_missing_canonical_documents_fail(self):
        for path in (self.root / "docs/research").glob("*.md"):
            path.unlink()
        self.assertTrue(self.errors())

    def test_missing_grill_or_workflow_reference_fails(self):
        for name in (".agents/skills/grilling/SKILL.md",
                     ".agents/skills/research-experiment-loop/references/document-contracts.md"):
            with self.subTest(name=name):
                (self.root / name).unlink()
                self.assertIn(name, "\n".join(self.errors()))
                self.write(name, "Restored workflow dependency\n")
        self.assertEqual(self.errors(), [])

    def test_frozen_nonexistent_change_and_conflicting_current_fail(self):
        self.plan.update(status="frozen", execution_authorized=True,
                         openspec_change_id="missing", plan_path="openspec/changes/missing")
        self.index["status"] = "frozen"
        self.current["status"] = "no_active_plan"
        self.flush()
        errors = "\n".join(self.errors())
        self.assertIn("missing directory", errors)
        self.assertIn("differs", errors)
        self.assertIn("status conflicts", errors)

    def test_running_without_manifest_or_plan_authority_fails(self):
        self.progress.update(status="running", active_run="missing-run", runs=[{
            "run_id": "missing-run", "openspec_change_id": self.change,
            "status": "running", "manifest_path": "does-not-exist.json",
        }])
        self.flush()
        errors = "\n".join(self.errors())
        self.assertIn("run status conflicts", errors)
        self.assertIn("missing file", errors)

    def test_completed_keywords_cannot_replace_evidence_paths(self):
        self.plan.update(status="completed", execution_authorized=True)
        self.index["status"] = "completed"
        self.current["status"] = "reviewing"
        self.flush()
        path = self.root / "docs/research/ACTIVE_PLAN.md"
        path.write_text(path.read_text() + "findings and reproducibility do not exist\n")
        errors = "\n".join(self.errors())
        self.assertIn("findings_path", errors)
        self.assertIn("reproducibility_path", errors)

    def test_running_identity_is_required(self):
        self.start_run()
        self.assertEqual(self.errors(), [])
        del self.manifest["config_hash"]
        del self.manifest["pid"]
        del self.manifest["started_at"]
        self.write_manifest()
        errors = "\n".join(self.errors())
        self.assertIn("config_hash", errors)
        self.assertIn("without PID", errors)
        self.assertIn("without process start time", errors)

    def test_manifest_cannot_claim_another_experiment_or_stale_status(self):
        self.start_run()
        self.manifest.update(experiment_id="another-experiment", status="completed")
        self.write_manifest()
        errors = "\n".join(self.errors())
        self.assertIn("manifest experiment_id differs", errors)
        self.assertIn("manifest status differs", errors)

    def test_primary_design_can_coexist_with_background_run(self):
        self.start_run()
        primary = "next-design"
        self.make_change(primary)
        self.index["experiments"].append({
            "experiment_id": primary, "openspec_change_id": primary,
            "plan_path": f"openspec/changes/{primary}",
            "status": "design_only", "execution_authorized": False,
        })
        self.index.update(primary_experiment=primary, status="design_only", active_experiment_count=2)
        self.current.update(status="planning", active_change=primary, active_changes=[self.change, primary])
        self.progress.update(status="not_started", active_run="none",
                             active_change=primary, active_changes=[self.change, primary])
        self.flush()
        self.assertEqual(self.errors(), [])

    def test_handoff_detects_untracked_workflow_reference(self):
        for name in ("AGENTS.md", "scripts/ops/validate_research_loop.py",
                     "scripts/gitbook/generate_navigation.py", "docs/SUMMARY.md"):
            self.write(name, "# Fixture dependency\n")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(validator.validate(self.root, check_openspec=False, handoff=True)[0], [])
        name = ".agents/skills/research-experiment-loop/references/state-machine.md"
        subprocess.run(["git", "rm", "--cached", "--", name], cwd=self.root, check=True, capture_output=True)
        errors = validator.validate(self.root, check_openspec=False, handoff=True)[0]
        self.assertIn(f"handoff: untracked evidence {name}", errors)

    def test_dirty_snapshot_must_exist_and_match_hash(self):
        self.start_run(dirty=True)
        self.assertIn("code_snapshot_path", "\n".join(self.errors()))
        body = "diff --git fixture\n"
        self.write("runs/run-a/code.patch", body)
        self.manifest.update(code_snapshot_path="runs/run-a/code.patch", code_snapshot_sha256="wrong")
        self.write_manifest()
        self.assertIn("snapshot hash mismatch", "\n".join(self.errors()))
        self.manifest["code_snapshot_sha256"] = hashlib.sha256(body.encode()).hexdigest()
        self.write_manifest()
        self.assertEqual(self.errors(), [])

    def test_multiple_designs_use_one_consistent_index(self):
        second = "parallel-diagnostic"
        self.make_change(second)
        self.index["experiments"].append({**self.plan, "experiment_id": second,
            "openspec_change_id": second, "plan_path": f"openspec/changes/{second}"})
        self.index["active_experiment_count"] = 2
        self.current["active_changes"].append(second)
        self.progress["active_changes"].append(second)
        self.flush()
        self.assertEqual(self.errors(), [])
        self.progress["active_changes"].remove(second)
        self.flush()
        self.assertIn("active_changes differs", "\n".join(self.errors()))

    def test_parallel_runs_must_not_share_output_directory(self):
        self.start_run()
        second = "second-diagnostic"
        self.make_change(second)
        second_plan = {**self.plan, "experiment_id": second, "openspec_change_id": second,
                       "plan_path": f"openspec/changes/{second}",
                       "protocol_sha256": validator.protocol_digest(self.root / "openspec/changes" / second)}
        self.index["experiments"].append(second_plan)
        self.index["active_experiment_count"] = 2
        self.current["active_changes"].append(second)
        self.progress["active_changes"].append(second)
        second_manifest = {**self.manifest, "run_id": "run-b", "openspec_change_id": second, "experiment_id": second,
                           "artifact_path": "runs/run-b/output", "protocol_sha256": second_plan["protocol_sha256"]}
        self.write("runs/run-b/manifest.yaml", yaml.safe_dump(second_manifest))
        self.progress["runs"].append({**self.run, "run_id": "run-b", "openspec_change_id": second,
                                      "manifest_path": "runs/run-b/manifest.yaml"})
        self.flush()
        self.assertEqual(self.errors(), [])
        second_manifest["artifact_path"] = self.manifest["artifact_path"]
        self.write("runs/run-b/manifest.yaml", yaml.safe_dump(second_manifest))
        self.assertIn("output directory shared", "\n".join(self.errors()))

    def test_completed_plan_with_run_and_review_records(self):
        self.start_run()
        self.run["status"] = "completed"
        self.manifest["status"] = "completed"
        self.write_manifest()
        self.progress["status"] = "completed"
        self.current["status"] = "reviewing"
        self.index["status"] = "completed"
        self.plan.update(status="completed", findings_path="docs/findings.md",
                         reproducibility_path="docs/reproduction.md", reproducibility_level="R1")
        self.write("docs/findings.md", "Scope-bounded findings with source artifacts\n")
        self.write("docs/reproduction.md", "Independent recompute command and differences\n")
        self.flush()
        self.assertEqual(self.errors(), [])


    def write_profile(self, **overrides):
        fields = {"registration": "plain", "navigation": "none", "language": "zh",
                  "minimum_reproducibility": "R1", "experiment_log_hook": False, "commit_guard": False,
                  "literature_gate": True, "python": "python3", **overrides}
        self.write_frontmatter("docs/research/PROFILE.md", fields)

    def test_plain_registration_checks_structure_without_the_cli(self):
        self.write_profile()
        errors = "\n".join(validator.validate(self.root)[0])
        self.assertIn("needs a '## ADDED/MODIFIED/REMOVED/RENAMED Requirements' section", errors)
        self.assertIn("tasks.md has no '- [ ]' item", errors)
        self.write(f"openspec/changes/{self.change}/tasks.md", "## 1. Check\n\n- [ ] 1.1 Verify row counts\n")
        self.write(f"openspec/changes/{self.change}/specs/audit/spec.md",
                   "## ADDED Requirements\n\n### Requirement: Paired comparison\nThe analysis compares conditions.\n")
        errors = "\n".join(validator.validate(self.root)[0])
        self.assertIn("has no '#### Scenario:'", errors)
        self.assertIn("must state SHALL or MUST", errors)
        self.write(f"openspec/changes/{self.change}/specs/audit/spec.md",
                   "## ADDED Requirements\n\n### Requirement: Paired comparison\nThe analysis SHALL pair by seed.\n\n"
                   "#### Scenario: Same seeds\n- **WHEN** two conditions run\n- **THEN** they share seeds\n")
        self.assertEqual(validator.validate(self.root)[0], [])

    def test_removed_requirement_needs_no_scenario(self):
        self.write_profile()
        self.write(f"openspec/changes/{self.change}/tasks.md", "- [x] 1.1 Done\n")
        self.write(f"openspec/changes/{self.change}/specs/audit/spec.md",
                   "## REMOVED Requirements\n\n### Requirement: Old metric\n**Reason**: replaced.\n")
        self.assertEqual(validator.validate(self.root)[0], [])

    def test_profile_values_are_validated(self):
        self.write_profile(registration="spreadsheet", literature_gate="sometimes")
        errors = "\n".join(validator.validate(self.root, check_openspec=False)[0])
        self.assertIn("registration must be one of", errors)
        self.assertIn("literature_gate must be true or false", errors)

    def test_missing_profile_is_a_note_not_an_error(self):
        errors, notes = validator.validate(self.root, check_openspec=False)
        self.assertEqual(errors, [])
        self.assertIn("PROFILE.md", "\n".join(notes))

    def test_handoff_needs_navigation_only_when_the_profile_publishes_one(self):
        self.write_profile(registration="openspec")
        self.write("AGENTS.md", "# Fixture\n")
        self.write("scripts/ops/validate_research_loop.py", "# Fixture\n")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True, capture_output=True)
        self.assertEqual(validator.validate(self.root, check_openspec=False, handoff=True)[0], [])
        self.write_profile(registration="openspec", navigation="gitbook")
        subprocess.run(["git", "add", "."], cwd=self.root, check=True, capture_output=True)
        errors = "\n".join(validator.validate(self.root, check_openspec=False, handoff=True)[0])
        self.assertIn("docs/SUMMARY.md", errors)


    def complete(self, level):
        self.start_run()
        self.write("runs/run-a/report.md", "Observed difference and its interval\n")
        self.write("runs/run-a/reproducibility.md", "Recomputation command, inputs and differences\n")
        self.plan.update(status="completed", findings_path="runs/run-a/report.md",
                         reproducibility_path="runs/run-a/reproducibility.md", reproducibility_level=level)
        self.index["status"] = "completed"
        self.current["status"] = "reviewing"
        self.run["status"] = self.manifest["status"] = "completed"
        self.progress["status"] = "completed"
        self.write_manifest()
        self.flush()

    def test_completed_plan_must_reach_the_projects_minimum_or_cite_an_exception(self):
        self.complete("R0")
        self.assertEqual(self.errors(), [])  # no profile: no minimum was ever recorded
        self.write_profile(registration="openspec", minimum_reproducibility="R1")
        self.assertIn("completed at R0, below the project's minimum R1", "\n".join(self.errors()))
        self.plan["reproducibility_exception_ref"] = "runs/run-a/missing.md"
        self.flush()
        self.assertIn("reproducibility_exception_ref: missing file", "\n".join(self.errors()))
        self.plan["reproducibility_exception_ref"] = "runs/run-a/report.md#exception"
        self.flush()
        self.assertEqual(self.errors(), [])
        del self.plan["reproducibility_exception_ref"]
        self.plan["reproducibility_level"] = "R2"
        self.flush()
        self.assertEqual(self.errors(), [])


if __name__ == "__main__":
    unittest.main()
