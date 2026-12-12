"""Real Git/tests with injected agents: workflow evidence, not model efficacy."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from software_factory.models import Config, FactoryError, Task
from software_factory.runner import run_task, resume_run
from software_factory import store
from software_factory.workspace import WorkspaceError


def git(repo, *argv):
    return subprocess.check_output(["git", "-C", str(repo), *argv], text=True, stderr=subprocess.STDOUT).strip()


class FixtureAgent:
    def __init__(self, *, reject=0, wrong_implementations=0, out_of_scope=False, mutate_review=False):
        self.roles = []
        self.reject = reject
        self.wrong = wrong_implementations
        self.out_of_scope = out_of_scope
        self.mutate_review = mutate_review
        self.implementations = 0

    def __call__(self, **kwargs):
        role, cwd = kwargs["role"], kwargs["cwd"]
        self.roles.append(role)
        if role == "researcher":
            output = {"summary": "calc returns the wrong value", "affected_paths": ["calc.py"],
                      "risks": [], "blocked": False, "blocker": ""}
        elif role == "planner":
            output = {"summary": "Correct the value", "steps": ["Return 2"],
                      "acceptance_checks": ["Run unittest"], "requires_human": False, "questions": []}
        elif role == "implementer":
            self.implementations += 1
            value = 0 if self.implementations <= self.wrong else 2
            (cwd / "calc.py").write_text(f"def value():\n    return {value}\n")
            if self.out_of_scope:
                (cwd / "unapproved.txt").write_text("outside allowed scope\n")
            output = {"summary": "Changed calc", "changed_paths": ["calc.py"], "blocked": False, "blocker": ""}
        else:
            if self.mutate_review:
                (cwd / "calc.py").write_text("def value():\n    return 99\n")
            rejected = self.roles.count("reviewer") <= self.reject
            output = {"summary": "Independent fixture review", "approved": not rejected,
                      "findings": [{"severity": "major", "path": "calc.py", "description": "Correct behavior"}] if rejected else []}
        return SimpleNamespace(output=output, raw_text=json.dumps(output),
                               duration_seconds=0.01, usage={}, command=["injected-agent"])


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Factory fixture")
        git(self.repo, "config", "user.email", "fixture@example.invalid")
        (self.repo / ".gitignore").write_text("__pycache__/\n")
        (self.repo / "calc.py").write_text("def value():\n    return 1\n")
        (self.repo / "test_calc.py").write_text("import unittest\nfrom calc import value\nclass TestValue(unittest.TestCase):\n    def test_value(self):\n        self.assertEqual(value(), 2)\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "fixture with defect")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.task = Task("fix-value", "Fix value", "value() must return 2", ["value() returns 2"],
                         [[sys.executable, "-B", "-m", "unittest", "discover", "-v"]], ["calc.py"])
        self.runs = self.root / "runs"

    def tearDown(self):
        self.temp.cleanup()

    def run_fixture(self, agent=None, config=None, task=None, **kwargs):
        return run_task(task or self.task, self.repo, self.runs, config or Config(),
                        adapter=agent or FixtureAgent(), **kwargs)

    def test_complete_flow_verifies_actual_patch_and_preserves_source(self):
        agent = FixtureAgent()
        record = self.run_fixture(agent)
        self.assertEqual(record["status"], "completed", record.get("reason"))
        self.assertEqual(record["score"]["outcome"], "pass")
        self.assertEqual(agent.roles, ["researcher", "planner", "implementer", "reviewer"])
        self.assertEqual(record["current_head"], record["reviewed_head"])
        self.assertEqual(record["current_head"], record["verified_head"])
        self.assertNotEqual(record["current_head"], self.base)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.base)
        self.assertIn("return 1", (self.repo / "calc.py").read_text())
        self.assertEqual(record["checks"][0]["exit_code"], 0)
        self.assertTrue(Path(record["checks"][0]["stdout_path"]).exists())
        self.assertIsNone(record["score"]["metrics"]["cost_usd"])
        self.assertEqual(resume_run(Path(record["run_dir"]), adapter=agent)["status"], "completed")
        self.assertEqual(len(agent.roles), 4)

    def test_review_repair_budget_is_enforced_by_host(self):
        agent = FixtureAgent(reject=99)
        record = self.run_fixture(agent)
        self.assertEqual(record["status"], "blocked")
        self.assertEqual(record["reason_code"], "repair_budget")
        self.assertEqual(record["repair_count"], 2)
        self.assertEqual(agent.implementations, 3)
        self.assertEqual(record["checks"], [])
        with self.assertRaises(FactoryError):
            resume_run(Path(record["run_dir"]), adapter=agent)

    def test_real_test_failure_repairs_and_rechecks_new_head(self):
        agent = FixtureAgent(wrong_implementations=1)
        record = self.run_fixture(agent)
        self.assertEqual(record["status"], "completed", record.get("reason"))
        self.assertEqual(record["repair_count"], 1)
        self.assertEqual(record["verification_attempts"][0][0]["status"], "failed")
        self.assertEqual(record["checks"][0]["status"], "passed")
        self.assertNotEqual(record["verification_attempts"][0][0]["head_sha"], record["current_head"])

    def test_approval_is_for_saved_plan_and_resume_does_not_repeat_research(self):
        agent = FixtureAgent()
        record = self.run_fixture(agent, task=replace(self.task, requires_plan_approval=True))
        self.assertEqual(record["status"], "awaiting_approval")
        self.assertEqual(agent.roles, ["researcher", "planner"])
        with self.assertRaises(FactoryError):
            resume_run(Path(record["run_dir"]), approve_plan="wrong", adapter=agent)
        resumed = resume_run(Path(record["run_dir"]), approve_plan=record["plan_digest"], adapter=agent)
        self.assertEqual(resumed["status"], "completed", resumed.get("reason"))
        self.assertEqual(agent.roles.count("researcher"), 1)

    def test_changed_plan_rejects_previous_approval(self):
        record = self.run_fixture(task=replace(self.task, requires_plan_approval=True))
        path = Path(record["run_dir"])
        (path / "plan.json").write_text('{"summary":"replaced"}')
        with self.assertRaises(FactoryError):
            resume_run(path, approve_plan=record["plan_digest"], adapter=FixtureAgent())

    def test_out_of_scope_patch_is_not_committed(self):
        record = self.run_fixture(FixtureAgent(out_of_scope=True))
        self.assertEqual(record["reason_code"], "scope_violation")
        self.assertEqual(record["current_head"], self.base)
        self.assertFalse(record["scope_ok"])
        self.assertEqual(record["checks"], [])

    def test_read_only_worker_mutation_cannot_pass_review(self):
        record = self.run_fixture(FixtureAgent(mutate_review=True))
        self.assertEqual(record["status"], "blocked")
        self.assertIn("read-only worker changed", record["reason"])
        self.assertIsNone(record["verified_head"])

    def test_invalid_read_only_response_is_not_reused_after_restoring_files(self):
        agent = FixtureAgent(mutate_review=True)
        record = self.run_fixture(agent)
        worktree = Path(record["workspace"]["path"])
        git(worktree, "restore", "calc.py")
        agent.mutate_review = False
        resumed = resume_run(Path(record["run_dir"]), adapter=agent)
        self.assertEqual(resumed["status"], "completed", resumed.get("reason"))
        self.assertEqual(agent.roles.count("reviewer"), 2)
        bad = [c for c in resumed["agent_calls"] if c["role"] == "reviewer"][0]
        self.assertEqual(bad["status"], "failed")
        self.assertFalse(bad["boundary_validated"])

    def test_interrupted_approval_still_blocks_implementation(self):
        agent = FixtureAgent()
        real_save = store.save
        interrupted = False

        def interrupt_after_save(path, record):
            nonlocal interrupted
            real_save(path, record)
            if path.name == "run.json" and record.get("status") == "awaiting_approval" and not interrupted:
                interrupted = True
                raise KeyboardInterrupt()

        with patch("software_factory.store.save", side_effect=interrupt_after_save):
            with self.assertRaises(KeyboardInterrupt):
                self.run_fixture(agent, task=replace(self.task, requires_plan_approval=True))
        path = next(self.runs.glob("*/run.json")).parent
        interrupted_record = store.load(path / "run.json")
        self.assertEqual(interrupted_record["status"], "blocked")
        resumed = resume_run(path, adapter=agent)
        self.assertEqual(resumed["status"], "awaiting_approval")
        self.assertEqual(agent.implementations, 0)
        accepted = resume_run(path, approve_plan=resumed["plan_digest"], adapter=agent)
        self.assertEqual(accepted["status"], "completed", accepted.get("reason"))

    def test_agent_budget_blocks_before_extra_invocation(self):
        agent = FixtureAgent()
        record = self.run_fixture(agent, config=Config(max_agent_calls=2))
        self.assertEqual(record["status"], "blocked")
        self.assertEqual(len(agent.roles), 2)
        self.assertIn("budget exhausted", record["reason"])

    def test_missing_check_can_resume_after_second_repair_without_more_edits(self):
        script = self.root / "external-check"
        task = replace(self.task, verification=[[str(script)]])
        agent = FixtureAgent(reject=2)
        record = self.run_fixture(agent, task=task)
        self.assertEqual(record["status"], "blocked")
        self.assertEqual(record["repair_count"], 2)
        self.assertEqual(record["phase"], "verify")
        script.write_text("#!/bin/sh\nexit 0\n")
        script.chmod(0o755)
        resumed = resume_run(Path(record["run_dir"]), adapter=agent)
        self.assertEqual(resumed["status"], "completed", resumed.get("reason"))
        self.assertEqual(agent.implementations, 3)

    def test_invalid_run_storage_does_not_touch_source(self):
        inside = self.repo / "generated-runs"
        with self.assertRaises(WorkspaceError):
            run_task(self.task, self.repo, inside, Config(), adapter=FixtureAgent())
        self.assertFalse(inside.exists())

    def test_duplicate_active_resume_is_locked(self):
        record = self.run_fixture(task=replace(self.task, requires_plan_approval=True))
        path = Path(record["run_dir"])
        with store.locked(path), self.assertRaises(FactoryError):
            resume_run(path, approve_plan=record["plan_digest"], adapter=FixtureAgent())


if __name__ == "__main__":
    unittest.main()
