"""Audit Agent Learning Kit run.v1 artifacts without copying run content."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_RUN_KIND = "agent-learning.run.v1"
_MAX_CASES = 10_000
_LIVE_VERDICTS = frozenset({"pass", "fail", "unstable", "void"})


def _object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"Agent Learning run {field} must be an object")
    return value


def _count(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        raise InputError(f"Agent Learning run {field} must be a non-negative integer")
    return value


def _task_run_audit(value: dict[str, Any]) -> dict[str, Any]:
    status = value.get("status")
    if not isinstance(status, str) or not status.strip():
        raise InputError("Agent Learning run status must be a non-empty string")
    exit_code = value.get("exit_code")
    if type(exit_code) is not int or exit_code < 0:
        raise InputError("Agent Learning run exit_code must be a non-negative integer")

    summary = _object(value.get("summary"), "summary")
    report = _object(value.get("report"), "report")
    results = report.get("results")
    if not isinstance(results, list) or len(results) > _MAX_CASES:
        raise InputError(
            f"Agent Learning run report.results must be an array of at most {_MAX_CASES} items"
        )

    passed_count = 0
    failed_count = 0
    for index, result in enumerate(results, start=1):
        row = _object(result, f"report.results[{index}]")
        passed = row.get("passed")
        if not isinstance(passed, bool):
            raise InputError(
                f"Agent Learning run report.results[{index}].passed must be a boolean"
            )
        passed_count += int(passed)
        failed_count += int(not passed)

    case_count = _count(summary.get("case_count"), "summary.case_count")
    declared_passed = _count(summary.get("passed_count"), "summary.passed_count")
    declared_failed = _count(summary.get("failed_count"), "summary.failed_count")
    counts_consistent = (
        case_count == len(results)
        and declared_passed == passed_count
        and declared_failed == failed_count
        and case_count == declared_passed + declared_failed
    )
    status_consistent = (
        status != "passed" or (exit_code == 0 and failed_count == 0)
    ) and (status != "failed" or exit_code != 0)
    return {
        "schema_version": 1,
        "report_type": "tracebench.agent_learning_run_audit.v1",
        "producer": "tracebench.agent-learning-run-import",
        "source_kind": _RUN_KIND,
        "run_profile": "simulation",
        "run_status": status,
        "exit_code": exit_code,
        "case_count": len(results),
        "passed_case_count": passed_count,
        "failed_case_count": failed_count,
        "summary_counts_consistent": counts_consistent,
        "status_consistent": status_consistent,
        "execution_passed": (
            counts_consistent
            and status_consistent
            and status == "passed"
            and case_count > 0
        ),
        "quality_assessment": "not_independently_evaluated_by_tracebench",
        "release_decision": "not_produced",
        "privacy": {
            "case_ids_included": False,
            "messages_included": False,
            "findings_included": False,
            "evaluation_details_included": False,
        },
    }


def _live_run_audit(value: dict[str, Any]) -> dict[str, Any]:
    live = _object(value.get("live_lane"), "live_lane")
    summary = _object(value.get("summary"), "summary")
    verdict = live.get("verdict")
    if not isinstance(verdict, str) or verdict not in _LIVE_VERDICTS:
        raise InputError("Agent Learning live_lane.verdict is not supported")
    if summary.get("verdict") != verdict:
        raise InputError("Agent Learning run and live_lane verdict values must match")

    repeats = _count(live.get("repeats"), "live_lane.repeats")
    if repeats == 0:
        raise InputError("Agent Learning live_lane.repeats must be greater than zero")
    completed = _count(live.get("repeats_completed"), "live_lane.repeats_completed")
    quarantined = _count(
        live.get("quarantined_repeats"), "live_lane.quarantined_repeats"
    )
    rows = live.get("per_repeat")
    if not isinstance(rows, list) or len(rows) > _MAX_CASES:
        raise InputError(
            f"Agent Learning live_lane.per_repeat must be an array of at most {_MAX_CASES} items"
        )
    passed_count = 0
    failed_count = 0
    unknown_count = 0
    quarantined_count = 0
    for index, item in enumerate(rows, start=1):
        row = _object(item, f"live_lane.per_repeat[{index}]")
        passed = row.get("passed")
        is_quarantined = row.get("quarantined")
        if passed is not None and not isinstance(passed, bool):
            raise InputError(
                f"Agent Learning live_lane.per_repeat[{index}].passed must be a boolean or null"
            )
        if not isinstance(is_quarantined, bool):
            raise InputError(
                f"Agent Learning live_lane.per_repeat[{index}].quarantined must be a boolean"
            )
        if (is_quarantined and passed is not None) or (
            not is_quarantined and passed is None
        ):
            raise InputError(
                f"Agent Learning live_lane.per_repeat[{index}] passed value is inconsistent with quarantine"
            )
        quarantined_count += int(is_quarantined)
        if passed is True:
            passed_count += 1
        elif passed is False:
            failed_count += 1
        else:
            unknown_count += 1

    summary_repeats = _count(summary.get("repeats"), "summary.repeats")
    summary_completed = _count(
        summary.get("repeats_completed"), "summary.repeats_completed"
    )
    summary_quarantined = _count(
        summary.get("quarantined_repeats"), "summary.quarantined_repeats"
    )
    counts_consistent = (
        completed <= repeats
        and completed == len(rows)
        and quarantined == quarantined_count
        and summary_repeats == repeats
        and summary_completed == completed
        and summary_quarantined == quarantined
    )
    pass_consistent = verdict != "pass" or (
        completed > 0
        and passed_count > 0
        and failed_count == 0
        and unknown_count == quarantined
    )
    return {
        "schema_version": 1,
        "report_type": "tracebench.agent_learning_run_audit.v1",
        "producer": "tracebench.agent-learning-run-import",
        "source_kind": _RUN_KIND,
        "run_profile": "live_lane",
        "run_status": verdict,
        "repeat_count": repeats,
        "completed_repeat_count": completed,
        "passed_repeat_count": passed_count,
        "failed_repeat_count": failed_count,
        "unknown_repeat_count": unknown_count,
        "quarantined_repeat_count": quarantined,
        "summary_counts_consistent": counts_consistent,
        "status_consistent": pass_consistent,
        "execution_passed": counts_consistent and pass_consistent and verdict == "pass",
        "quality_assessment": "not_independently_evaluated_by_tracebench",
        "release_decision": "not_produced",
        "privacy": {
            "run_ids_included": False,
            "repeat_details_included": False,
            "transcript_paths_included": False,
            "failure_details_included": False,
            "findings_included": False,
        },
    }


def audit_agent_learning_run(value: Any) -> dict[str, Any]:
    """Validate one public run.v1 envelope and return aggregate evidence only."""
    artifact = _object(value, "artifact")
    if artifact.get("kind") != _RUN_KIND:
        raise InputError(f"Agent Learning run kind must be {_RUN_KIND!r}")
    if "live_lane" in artifact:
        return _live_run_audit(artifact)
    return _task_run_audit(artifact)
