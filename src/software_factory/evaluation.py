"""Evaluate recorded factory evidence without an LLM judge or guessed costs.

Task success requires current-head verification, current-head approved review,
and an explicit successful scope check. These are evidence checks, not a claim
that the implementation is semantically correct. Efficiency is descriptive
unless ``task.efficiency_target`` supplies measurable upper bounds. Its score
does not change the task's correctness outcome.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import math
from typing import Any


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def _duration(record: dict) -> float | None:
    explicit = _number(record.get("duration_seconds"))
    if explicit is not None:
        return explicit
    start, finish = record.get("started_at"), record.get("finished_at")
    if not isinstance(start, str) or not isinstance(finish, str):
        return None
    try:
        elapsed = (
            datetime.fromisoformat(finish.replace("Z", "+00:00"))
            - datetime.fromisoformat(start.replace("Z", "+00:00"))
        ).total_seconds()
    except (ValueError, TypeError, OverflowError):
        return None
    return _number(elapsed)


def _dimension(name: str, status: str, evidence: list[str], score: float | None = None) -> dict:
    return {
        "name": name,
        "status": status,
        "score": (1.0 if status == "passed" else 0.0) if score is None else score,
        "evidence": evidence,
    }


def _verification(record: dict, head: str | None) -> dict:
    if not head:
        return _dimension("evidence", "unavailable", ["Current commit is not recorded."])
    verified = record.get("verified_head")

    # A repaired run may retain checks from earlier commits and retries. Use the
    # last result of each command at the current head, never an older green run.
    latest: dict[tuple[str, ...], dict] = {}
    malformed = False
    for check in record.get("checks", []) or []:
        if not isinstance(check, dict) or check.get("head_sha") != head:
            continue
        argv = check.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
            malformed = True
            continue
        latest[tuple(argv)] = check
    if malformed:
        return _dimension("evidence", "unavailable", ["A current-head check lacks a usable command record."])
    if not latest:
        if verified and verified != head:
            return _dimension("evidence", "failed", ["Verification belongs to a different commit."])
        return _dimension("evidence", "unavailable", ["No check results exist for the current commit."])

    failures, unavailable = [], []
    for argv, check in latest.items():
        exit_code = check.get("exit_code")
        valid_exit = isinstance(exit_code, int) and not isinstance(exit_code, bool)
        label = repr(list(argv))
        if check.get("status") in {"failed", "timed_out", "timeout", "stale"} or (valid_exit and exit_code != 0):
            failures.append(f"{label}: {check.get('status')}, exit_code={exit_code!r}.")
        elif check.get("status") != "passed" or not valid_exit:
            unavailable.append(f"{label}: complete passing evidence is unavailable.")
    if failures:
        return _dimension("evidence", "failed", failures + unavailable)
    if unavailable:
        return _dimension("evidence", "unavailable", unavailable)
    if not verified:
        return _dimension("evidence", "unavailable", ["Checks passed, but no verified commit is recorded."])
    if verified != head:
        return _dimension("evidence", "failed", ["Verification belongs to a different commit."])
    return _dimension("evidence", "passed", [f"{len(latest)} recorded command(s) passed at {head}."])


def _review(record: dict, head: str | None) -> dict:
    review = record.get("review")
    reviewed = record.get("reviewed_head")
    if not head or not reviewed or not isinstance(review, dict):
        return _dimension("review", "unavailable", ["Current-head review evidence is missing."])
    if reviewed != head:
        return _dimension("review", "failed", ["Review belongs to a different commit."])
    if review.get("approved") is False:
        return _dimension("review", "failed", ["The recorded reviewer did not approve this commit."])
    if review.get("approved") is not True:
        return _dimension("review", "unavailable", ["The review has no explicit boolean approval."])
    return _dimension("review", "passed", [f"An explicit approval is recorded for {head}."])


def _usage(record: dict) -> dict:
    raw_calls = record.get("agent_calls")
    calls = [call if isinstance(call, dict) else {} for call in raw_calls] if isinstance(raw_calls, list) else []
    costs = []
    reported_costs = []
    recorded = []
    for call in calls:
        usage = call.get("usage")
        if isinstance(usage, dict):
            cost = _number(usage.get("cost_usd"))
            if cost is not None:
                costs.append(cost)
            reported_cost = _number(usage.get("total_cost_usd"))
            if reported_cost is not None:
                reported_costs.append(reported_cost)
        recorded.append({
            "role": call.get("role"),
            "provider": call.get("provider", record.get("provider")),
            "status": call.get("status"),
            "duration_seconds": _number(call.get("duration_seconds")),
            "usage": deepcopy(usage) if isinstance(usage, dict) else None,
        })
    complete = bool(calls) and len(costs) == len(calls)
    reported_complete = bool(calls) and len(reported_costs) == len(calls)
    return {
        "agent_call_count": len(calls),
        "successful_agent_calls": sum(call.get("status") == "success" for call in calls),
        "failed_agent_calls": sum(call.get("status") == "failed" for call in calls),
        "cost_usd": sum(costs) if complete else None,
        "known_cost_subtotal_usd": sum(costs) if costs else None,
        "cost_known_call_count": len(costs),
        "cost_complete": complete,
        "reported_cost_usd": sum(reported_costs) if reported_complete else None,
        "known_reported_cost_subtotal_usd": sum(reported_costs) if reported_costs else None,
        "reported_cost_known_call_count": len(reported_costs),
        "reported_cost_complete": reported_complete,
        "reported_cost_basis": "provider_reported_not_invoice",
        "recorded_provider_usage": recorded,
    }


def _efficiency(task: dict, metrics: dict) -> dict:
    target = task.get("efficiency_target")
    if target is None:
        return {"name": "efficiency", "status": "descriptive", "score": None,
                "evidence": ["No explicit efficiency target; recorded duration, calls and repairs are descriptive only."]}
    fields = {"max_duration_seconds": "duration_seconds", "max_agent_calls": "agent_call_count",
              "max_repairs": "repair_count", "max_cost_usd": "cost_usd"}
    if not isinstance(target, dict) or not target or set(target) - set(fields):
        return {"name": "efficiency", "status": "unavailable", "score": None,
                "evidence": ["Efficiency target is empty, invalid or contains unsupported bounds."]}
    results, evidence = [], []
    for key, bound in target.items():
        limit = _number(bound)
        actual = metrics[fields[key]]
        if limit is None or actual is None:
            results.append(None)
            evidence.append(f"{key}: comparison unavailable; bound={bound!r}, recorded={actual!r}.")
        else:
            results.append(actual <= limit)
            evidence.append(f"{key}: recorded={actual}, bound={limit}, passed={actual <= limit}.")
    status = "failed" if False in results else "unavailable" if None in results else "passed"
    score = None if None in results else sum(results) / len(results)
    return {"name": "efficiency", "status": status, "score": score, "evidence": evidence}


def score_run(record: dict) -> dict:
    """Score deterministic evidence for one persisted run; never estimate costs.

    ``outcome`` is ``pass``, ``blocked`` or ``fail``. A completed run without
    complete passing evidence fails this contract. Unfinished/approval-waiting
    runs are blocked. Only current-head check results and review are usable.
    An optional ``task.efficiency_target`` accepts ``max_duration_seconds``,
    ``max_agent_calls``, ``max_repairs`` and ``max_cost_usd``. Without it the
    efficiency score is ``None``. No dimension is an LLM quality judgment.
    """
    if not isinstance(record, dict):
        raise ValueError("A run record must be a dictionary.")
    task = record.get("task") if isinstance(record.get("task"), dict) else {}
    head = record.get("current_head")
    head = head if isinstance(head, str) and head.strip() else None
    repair_count = record.get("repair_count")
    repairs = repair_count if isinstance(repair_count, int) and not isinstance(repair_count, bool) and repair_count >= 0 else None
    metrics = {"duration_seconds": _duration(record), "repair_count": repairs, **_usage(record)}
    scope = record.get("scope_ok")
    scope_status = "passed" if scope is True else "failed" if scope is False else "unavailable"
    dimensions = {
        "evidence": _verification(record, head),
        "scope": _dimension("scope", scope_status, [f"Recorded scope_ok={scope!r}."]),
        "review": _review(record, head),
        "efficiency": _efficiency(task, metrics),
    }
    run_status = record.get("status")
    if run_status == "completed":
        outcome = "pass" if all(dimensions[key]["status"] == "passed" for key in ("evidence", "scope", "review")) else "fail"
    else:
        outcome = "fail" if run_status == "failed" else "blocked"
    return {
        "run_id": record.get("run_id"), "task_id": task.get("id"), "run_status": run_status,
        "outcome": outcome,
        "validation_state": {"passed": "succeeded", "failed": "failed", "unavailable": "unavailable"}[dimensions["evidence"]["status"]],
        "dimensions": dimensions, "metrics": metrics,
        "interpretation": "Evidence contract only; passing checks and recorded approval do not prove semantic correctness.",
    }


def _summary(values: list[float | int | None]) -> dict:
    known = [value for value in values if value is not None]
    return {"total": sum(known) if known else None,
            "average": sum(known) / len(known) if known else None,
            "known_runs": len(known), "total_runs": len(values),
            "complete": bool(values) and len(known) == len(values)}


def aggregate_runs(records: list[dict]) -> dict:
    """Summarize outcomes and recorded metrics, exposing missing-data coverage.

    Duration/repair averages include known records only and report coverage.
    Full dollar totals and means require an exact cost for every agent call
    in every run. Provider-reported ``total_cost_usd`` values are aggregated
    separately and explicitly are not invoice costs. Partial known dollar
    subtotals are separately labeled.
    """
    scores = [score_run(record) for record in records]
    metrics = [score["metrics"] for score in scores]
    counts = {outcome: sum(score["outcome"] == outcome for score in scores) for outcome in ("pass", "blocked", "fail")}
    cost_complete = bool(metrics) and all(metric["cost_complete"] for metric in metrics)
    known_costs = [metric["known_cost_subtotal_usd"] for metric in metrics if metric["known_cost_subtotal_usd"] is not None]
    known_total = sum(known_costs) if known_costs else None
    reported_complete = bool(metrics) and all(metric["reported_cost_complete"] for metric in metrics)
    known_reported = [metric["known_reported_cost_subtotal_usd"] for metric in metrics
                      if metric["known_reported_cost_subtotal_usd"] is not None]
    known_reported_total = sum(known_reported) if known_reported else None
    return {
        "run_count": len(records), "counts": counts,
        "pass_rate": counts["pass"] / len(records) if records else None,
        "duration_seconds": _summary([metric["duration_seconds"] for metric in metrics]),
        "repair_count": _summary([metric["repair_count"] for metric in metrics]),
        "agent_calls": {
            "total": sum(metric["agent_call_count"] for metric in metrics),
            "success": sum(metric["successful_agent_calls"] for metric in metrics),
            "failed": sum(metric["failed_agent_calls"] for metric in metrics),
        },
        "cost_usd": {
            "total": known_total if cost_complete else None,
            "average": known_total / len(records) if cost_complete else None,
            "known_subtotal": known_total,
            "known_calls": sum(metric["cost_known_call_count"] for metric in metrics),
            "total_calls": sum(metric["agent_call_count"] for metric in metrics),
            "complete": cost_complete,
        },
        "reported_cost_usd": {
            "total": known_reported_total if reported_complete else None,
            "average": known_reported_total / len(records) if reported_complete else None,
            "known_subtotal": known_reported_total,
            "known_calls": sum(metric["reported_cost_known_call_count"] for metric in metrics),
            "total_calls": sum(metric["agent_call_count"] for metric in metrics),
            "complete": reported_complete,
            "basis": "provider_reported_not_invoice",
        },
        "recorded_provider_usage": [
            {"run_id": score["run_id"], "task_id": score["task_id"], "calls": score["metrics"]["recorded_provider_usage"]}
            for score in scores
        ],
    }


def _index(records: list[dict], label: str) -> dict[str, dict]:
    if not records:
        raise ValueError(f"{label} must contain at least one task run.")
    indexed = {}
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("task"), dict):
            raise ValueError(f"{label} has a run without a task dictionary.")
        task_id = record["task"].get("id")
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError(f"{label} has a missing task ID.")
        if task_id in indexed:
            raise ValueError(f"{label} has duplicate task ID: {task_id}.")
        base = record.get("base_sha")
        if not isinstance(base, str) or not base.strip():
            raise ValueError(f"{label} task {task_id} has no base_sha.")
        indexed[task_id] = record
    return indexed


def compare_benchmarks(baseline: list[dict], candidate: list[dict]) -> dict:
    """Compare exactly matched tasks at identical bases, without declaring a winner.

    Empty runs, duplicate/missing task IDs, unequal task contracts and missing
    or different base commits are rejected. Model/configuration changes remain
    allowed. Timing, repair and dollar deltas are withheld unless both compared
    collections have complete observations.
    """
    before, after = _index(baseline, "baseline"), _index(candidate, "candidate")
    if set(before) != set(after):
        raise ValueError("Benchmark task_id sets must match exactly; unmatched or fewer tasks cannot be compared.")
    tasks = sorted(before)
    for task_id in tasks:
        if before[task_id]["base_sha"] != after[task_id]["base_sha"]:
            raise ValueError(f"Benchmark base_sha differs for task {task_id}.")
        if before[task_id]["task"] != after[task_id]["task"]:
            raise ValueError(f"Benchmark task contract differs for task {task_id}; acceptance and verification must remain unchanged.")
    baseline_summary = aggregate_runs([before[task_id] for task_id in tasks])
    candidate_summary = aggregate_runs([after[task_id] for task_id in tasks])

    def delta(key: str, field: str) -> float | None:
        old, new = baseline_summary[key], candidate_summary[key]
        return new[field] - old[field] if old["complete"] and new["complete"] else None

    return {
        "task_count": len(tasks), "task_ids": tasks,
        "base_sha_by_task": {task_id: before[task_id]["base_sha"] for task_id in tasks},
        "baseline": baseline_summary, "candidate": candidate_summary,
        "deltas": {
            "pass_count": candidate_summary["counts"]["pass"] - baseline_summary["counts"]["pass"],
            "pass_rate": candidate_summary["pass_rate"] - baseline_summary["pass_rate"],
            "average_duration_seconds": delta("duration_seconds", "average"),
            "average_repair_count": delta("repair_count", "average"),
            "total_cost_usd": delta("cost_usd", "total"),
            "average_cost_usd": delta("cost_usd", "average"),
            "total_reported_cost_usd": delta("reported_cost_usd", "total"),
            "average_reported_cost_usd": delta("reported_cost_usd", "average"),
        },
        "interpretation": "Describes only the supplied matched task runs; no general model superiority or future savings is established.",
    }
