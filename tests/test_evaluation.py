"""Behavioral tests for honest, commit-bound evidence and benchmark reporting."""

from copy import deepcopy
import unittest

from software_factory.evaluation import aggregate_runs, compare_benchmarks, score_run


HEAD = "a" * 40
OLD_HEAD = "b" * 40
BASE = "c" * 40


def run_record(task_id="fix-example"):
    return {
        "run_id": f"run-{task_id}", "task": {"id": task_id, "title": "Fix the example"},
        "base_sha": BASE, "status": "completed", "current_head": HEAD,
        "reviewed_head": HEAD, "verified_head": HEAD, "repair_count": 0,
        "agent_calls": [{"role": "implement", "status": "success", "duration_seconds": 12,
                         "usage": {"input_tokens": 100, "output_tokens": 20, "cost_usd": 0.25}}],
        "checks": [{"argv": ["python", "-m", "unittest"], "exit_code": 0,
                    "status": "passed", "head_sha": HEAD, "duration_seconds": 1}],
        "review": {"approved": True, "findings": []}, "scope_ok": True,
        "started_at": "2026-12-12T10:00:00+00:00", "finished_at": "2026-12-12T10:00:30+00:00",
        "duration_seconds": 30,
    }


class RunEvaluationTests(unittest.TestCase):
    def test_success_requires_recorded_current_commit_evidence(self):
        result = score_run(run_record())
        self.assertEqual("pass", result["outcome"])
        self.assertEqual("succeeded", result["validation_state"])
        for name in ("evidence", "scope", "review"):
            self.assertEqual(1.0, result["dimensions"][name]["score"])
            self.assertTrue(result["dimensions"][name]["evidence"])
        self.assertIsNone(result["dimensions"]["efficiency"]["score"])
        self.assertEqual("descriptive", result["dimensions"]["efficiency"]["status"])

    def test_stale_review_and_verification_cannot_pass(self):
        for field in ("reviewed_head", "verified_head"):
            with self.subTest(field=field):
                record = run_record()
                record[field] = OLD_HEAD
                self.assertEqual("fail", score_run(record)["outcome"])

    def test_missing_head_does_not_pass_through_null_equality(self):
        record = run_record()
        record.update(current_head=None, reviewed_head=None, verified_head=None)
        self.assertEqual("fail", score_run(record)["outcome"])
        self.assertEqual("unavailable", score_run(record)["validation_state"])

    def test_old_green_checks_cannot_verify_new_commit(self):
        record = run_record()
        record["checks"][0]["head_sha"] = OLD_HEAD
        result = score_run(record)
        self.assertEqual("fail", result["outcome"])
        self.assertEqual("unavailable", result["validation_state"])

    def test_declined_or_unavailable_approval_and_scope_are_not_passes(self):
        for approval in (False, None, "true"):
            with self.subTest(approval=approval):
                record = run_record()
                record["review"]["approved"] = approval
                self.assertEqual("fail", score_run(record)["outcome"])
        for scope in (False, None, "true"):
            with self.subTest(scope=scope):
                record = run_record()
                record["scope_ok"] = scope
                self.assertEqual("fail", score_run(record)["outcome"])

    def test_repaired_run_uses_latest_result_per_command_at_current_head(self):
        record = run_record()
        passed = deepcopy(record["checks"][0])
        stale_failure = {**passed, "head_sha": OLD_HEAD, "exit_code": 1, "status": "failed"}
        retried_failure = {**passed, "exit_code": 1, "status": "failed"}
        record["checks"] = [stale_failure, retried_failure, passed]
        self.assertEqual("pass", score_run(record)["outcome"])
        record["checks"].append(retried_failure)
        self.assertEqual("fail", score_run(record)["outcome"])

    def test_failed_validation_is_distinct_from_missing_validation(self):
        for check_status, exit_code in (("failed", 1), ("timed_out", None),
                                        ("timeout", None), ("stale", 0), ("passed", 7)):
            with self.subTest(check_status=check_status, exit_code=exit_code):
                record = run_record()
                record["verified_head"] = None
                record["checks"][0].update(status=check_status, exit_code=exit_code)
                self.assertEqual("failed", score_run(record)["validation_state"])
        record = run_record()
        record["checks"] = []
        self.assertEqual("unavailable", score_run(record)["validation_state"])
        record["checks"] = [{"argv": ["check"], "status": "unavailable", "head_sha": HEAD}]
        self.assertEqual("unavailable", score_run(record)["validation_state"])

    def test_check_must_have_explicit_zero_exit_and_command(self):
        for patch in ({"exit_code": None}, {"exit_code": False}, {"argv": None}):
            with self.subTest(patch=patch):
                record = run_record()
                record["checks"][0].update(patch)
                result = score_run(record)
                self.assertEqual("fail", result["outcome"])
                self.assertEqual("unavailable", result["validation_state"])

    def test_waiting_for_approval_and_blocked_are_not_failed_or_passed(self):
        for status in ("awaiting_approval", "blocked", "running"):
            record = run_record()
            record["status"] = status
            self.assertEqual("blocked", score_run(record)["outcome"])
        record["status"] = "failed"
        self.assertEqual("fail", score_run(record)["outcome"])

    def test_partial_usage_does_not_invent_total_dollars(self):
        record = run_record()
        record["agent_calls"].append({"role": "review", "status": "success",
                                      "usage": {"input_tokens": 200, "output_tokens": 10}})
        metrics = score_run(record)["metrics"]
        self.assertIsNone(metrics["cost_usd"])
        self.assertEqual(0.25, metrics["known_cost_subtotal_usd"])
        self.assertFalse(metrics["cost_complete"])
        self.assertEqual(200, metrics["recorded_provider_usage"][1]["usage"]["input_tokens"])
        record["agent_calls"] = []
        self.assertIsNone(score_run(record)["metrics"]["cost_usd"])

    def test_exact_costs_include_failed_provider_calls_and_zero(self):
        record = run_record()
        record["agent_calls"].extend([
            {"role": "review", "status": "failed", "usage": {"cost_usd": 0.5}},
            {"role": "review", "status": "success", "usage": {"cost_usd": 0}},
        ])
        metrics = score_run(record)["metrics"]
        self.assertEqual(0.75, metrics["cost_usd"])
        self.assertEqual(3, metrics["cost_known_call_count"])
        self.assertEqual(1, metrics["failed_agent_calls"])

    def test_invalid_costs_and_malformed_calls_cannot_look_complete(self):
        for invalid in (True, -1, "1.00", float("nan"), float("inf")):
            with self.subTest(invalid=invalid):
                record = run_record()
                record["agent_calls"][0]["usage"]["cost_usd"] = invalid
                self.assertIsNone(score_run(record)["metrics"]["cost_usd"])
        record = run_record()
        record["agent_calls"].append("missing call details")
        self.assertIsNone(score_run(record)["metrics"]["cost_usd"])

    def test_provider_reported_cost_is_separate_from_exact_cost(self):
        record = run_record()
        record["agent_calls"][0]["usage"] = {"total_cost_usd": 0.3, "input_tokens": 100}
        metrics = score_run(record)["metrics"]
        self.assertIsNone(metrics["cost_usd"])
        self.assertEqual(0.3, metrics["reported_cost_usd"])
        self.assertEqual("provider_reported_not_invoice", metrics["reported_cost_basis"])
        record["agent_calls"].append({"role": "review", "status": "success", "usage": {}})
        metrics = score_run(record)["metrics"]
        self.assertIsNone(metrics["reported_cost_usd"])
        self.assertEqual(0.3, metrics["known_reported_cost_subtotal_usd"])

    def test_latency_preserves_zero_and_can_use_timestamp_offsets(self):
        record = run_record()
        record["duration_seconds"] = 0
        self.assertEqual(0, score_run(record)["metrics"]["duration_seconds"])
        del record["duration_seconds"]
        record["started_at"] = "2026-12-12T17:00:00+07:00"
        record["finished_at"] = "2026-12-12T10:00:30Z"
        self.assertEqual(30, score_run(record)["metrics"]["duration_seconds"])
        record["finished_at"] = "2026-12-12T09:00:00Z"
        self.assertIsNone(score_run(record)["metrics"]["duration_seconds"])

    def test_explicit_efficiency_bounds_do_not_masquerade_as_correctness(self):
        record = run_record()
        record["task"]["efficiency_target"] = {"max_duration_seconds": 20, "max_repairs": 0}
        result = score_run(record)
        self.assertEqual(0.5, result["dimensions"]["efficiency"]["score"])
        self.assertEqual("failed", result["dimensions"]["efficiency"]["status"])
        self.assertEqual("pass", result["outcome"])

    def test_cost_target_remains_unknown_without_recorded_cost(self):
        record = run_record()
        record["task"]["efficiency_target"] = {"max_cost_usd": 1}
        record["agent_calls"][0]["usage"].pop("cost_usd")
        result = score_run(record)["dimensions"]["efficiency"]
        self.assertIsNone(result["score"])
        self.assertEqual("unavailable", result["status"])

    def test_score_does_not_mutate_or_alias_usage(self):
        record = run_record()
        original = deepcopy(record)
        result = score_run(record)
        result["metrics"]["recorded_provider_usage"][0]["usage"]["cost_usd"] = 100
        self.assertEqual(original, record)


class AggregateAndBenchmarkTests(unittest.TestCase):
    def test_aggregate_counts_and_unknown_cost_coverage(self):
        passed, blocked, failed = (run_record(name) for name in ("one", "two", "three"))
        blocked["status"] = "awaiting_approval"
        failed["status"] = "failed"
        failed["agent_calls"][0]["usage"].pop("cost_usd")
        failed["duration_seconds"] = None
        failed.pop("finished_at")
        result = aggregate_runs([passed, blocked, failed])
        self.assertEqual({"pass": 1, "blocked": 1, "fail": 1}, result["counts"])
        self.assertAlmostEqual(1 / 3, result["pass_rate"])
        self.assertEqual(30, result["duration_seconds"]["average"])
        self.assertEqual(2, result["duration_seconds"]["known_runs"])
        self.assertFalse(result["duration_seconds"]["complete"])
        self.assertIsNone(result["cost_usd"]["total"])
        self.assertIsNone(result["cost_usd"]["average"])
        self.assertEqual(0.5, result["cost_usd"]["known_subtotal"])

    def test_empty_aggregate_has_no_fake_rate_or_mean(self):
        result = aggregate_runs([])
        self.assertEqual(0, result["run_count"])
        self.assertEqual({"pass": 0, "blocked": 0, "fail": 0}, result["counts"])
        self.assertIsNone(result["pass_rate"])
        self.assertIsNone(result["duration_seconds"]["average"])
        self.assertIsNone(result["cost_usd"]["total"])

    def test_exact_aggregate_zero_values_are_valid(self):
        record = run_record()
        record["duration_seconds"] = 0
        record["agent_calls"][0]["usage"]["cost_usd"] = 0
        result = aggregate_runs([record])
        self.assertEqual(0, result["duration_seconds"]["average"])
        self.assertEqual(0, result["repair_count"]["total"])
        self.assertEqual(0, result["cost_usd"]["total"])
        self.assertTrue(result["cost_usd"]["complete"])

    def test_reported_cost_aggregation_and_comparison_do_not_become_invoice_savings(self):
        baseline, candidate = run_record(), run_record()
        baseline["agent_calls"][0]["usage"] = {"total_cost_usd": 0.8}
        candidate["agent_calls"][0]["usage"] = {"total_cost_usd": 0.5}
        result = compare_benchmarks([baseline], [candidate])
        self.assertIsNone(result["baseline"]["cost_usd"]["total"])
        self.assertIsNone(result["deltas"]["total_cost_usd"])
        self.assertEqual("provider_reported_not_invoice", result["baseline"]["reported_cost_usd"]["basis"])
        self.assertAlmostEqual(-0.3, result["deltas"]["total_reported_cost_usd"])
        candidate["agent_calls"][0]["usage"]["total_cost_usd"] = True
        partial = aggregate_runs([baseline, candidate])["reported_cost_usd"]
        self.assertIsNone(partial["total"])
        self.assertEqual(0.8, partial["known_subtotal"])
        self.assertEqual(1, partial["known_calls"])

    def test_comparison_rejects_unmatched_duplicate_empty_or_missing_tasks(self):
        invalid_pairs = [([], []), ([run_record("a")], [run_record("b")]),
                         ([run_record("a"), run_record("b")], [run_record("a")]),
                         ([run_record("a"), run_record("a")], [run_record("a")]),
                         ([run_record("a")], [run_record(None)])]
        for before, after in invalid_pairs:
            with self.subTest(before=before, after=after):
                with self.assertRaises(ValueError):
                    compare_benchmarks(before, after)

    def test_comparison_rejects_different_or_missing_base_commit(self):
        for base in (OLD_HEAD, None, ""):
            with self.subTest(base=base):
                candidate = run_record()
                candidate["base_sha"] = base
                with self.assertRaises(ValueError):
                    compare_benchmarks([run_record()], [candidate])

    def test_comparison_rejects_weakened_acceptance_or_tests_under_same_id(self):
        baseline = run_record()
        baseline["task"].update(
            description="Fix the regression without changing the public API.",
            acceptance_criteria=["Existing cases pass", "New regression case passes"],
            verification=[["python3", "-m", "unittest"]],
            allowed_paths=["src/**", "tests/**"],
        )
        weaker_contracts = [
            {"acceptance_criteria": ["Existing cases pass"]},
            {"verification": [["true"]]},
            {"description": "Report success without fixing the regression."},
            {"allowed_paths": ["**"]},
        ]
        for change in weaker_contracts:
            with self.subTest(change=change):
                candidate = deepcopy(baseline)
                candidate["task"].update(change)
                with self.assertRaisesRegex(ValueError, "task contract"):
                    compare_benchmarks([baseline], [candidate])

    def test_same_task_can_compare_different_provider_configurations(self):
        baseline = run_record()
        candidate = deepcopy(baseline)
        baseline["config"] = {"provider": "codex", "model": "baseline-model"}
        candidate["config"] = {"provider": "claude", "model": "candidate-model"}
        self.assertEqual(1, compare_benchmarks([baseline], [candidate])["task_count"])

    def test_comparison_aligns_by_id_and_reports_only_observed_deltas(self):
        before = [run_record("a"), run_record("b")]
        after = [run_record("b"), run_record("a")]
        after[0]["duration_seconds"] = 10
        after[0]["agent_calls"][0]["usage"]["cost_usd"] = 0.1
        after[1]["status"] = "blocked"
        result = compare_benchmarks(before, after)
        self.assertEqual(["a", "b"], result["task_ids"])
        self.assertEqual(-1, result["deltas"]["pass_count"])
        self.assertEqual(-10, result["deltas"]["average_duration_seconds"])
        self.assertAlmostEqual(-0.15, result["deltas"]["total_cost_usd"])
        self.assertNotIn("winner", result)
        self.assertNotIn("best_model", result)

    def test_partial_observations_do_not_compare_different_subsets(self):
        before = [run_record("a"), run_record("b")]
        after = [run_record("a"), run_record("b")]
        after[1]["duration_seconds"] = None
        after[1].pop("finished_at")
        after[0]["agent_calls"][0]["usage"].pop("cost_usd")
        result = compare_benchmarks(before, after)
        self.assertIsNone(result["deltas"]["average_duration_seconds"])
        self.assertIsNone(result["deltas"]["total_cost_usd"])
        self.assertIsNone(result["deltas"]["average_cost_usd"])


if __name__ == "__main__":
    unittest.main()
