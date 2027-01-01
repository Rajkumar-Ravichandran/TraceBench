"""Import portable Future AGI simulation rollups into RELAI discover audits."""

from __future__ import annotations

import hashlib
from typing import Any

from .errors import InputError

_SCHEMA = "futureagi.sim_rollup/v1"
_GAP_VERDICTS = frozenset({
    "goal_shortfall",
    "sim_harness_error",
    "persona_dropout",
    "guardrail_block",
    "inconclusive",
})
_MAX_SCENARIOS = 10_000
_MAX_FINDINGS = 24


def _label(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise InputError(f"Future AGI {field} must be a non-empty string of at most 200 characters")
    return value.strip()


def load_futureagi_portable_summary(value: Any) -> dict[str, Any]:
    """Validate a Future AGI `futureagi.sim_rollup/v1` summary."""
    if not isinstance(value, dict):
        raise InputError("Future AGI portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("Future AGI portable summary schema_version must be 1")
    if value.get("fagi_schema") != _SCHEMA:
        raise InputError(f"Future AGI portable summary fagi_schema must be {_SCHEMA!r}")
    run_id = _label(value.get("run_id"), "run_id")
    _label(value.get("simulation_label"), "simulation_label")
    _label(value.get("agent_label"), "agent_label")

    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("Future AGI portable summary summary must be an object")
    raw_scenarios = value.get("scenario_results")
    if not isinstance(raw_scenarios, list) or not raw_scenarios:
        raise InputError("Future AGI portable summary scenario_results must be a non-empty array")
    if len(raw_scenarios) > _MAX_SCENARIOS:
        raise InputError(f"Future AGI portable summary exceeds {_MAX_SCENARIOS} scenarios")

    scenarios: list[dict[str, Any]] = []
    seen: set[str] = set()
    fulfilled = 0
    for index, row in enumerate(raw_scenarios, start=1):
        where = f"Future AGI scenario_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        scenario_id = _label(row.get("scenario_id"), "scenario_id")
        if scenario_id in seen:
            raise InputError(f"Future AGI scenario_id {scenario_id!r} is duplicated")
        seen.add(scenario_id)

        required = row.get("goals_required")
        graded = row.get("goals_graded")
        passed = row.get("goals_passed")
        if type(required) is not int or required < 1:
            raise InputError(f"{where} goals_required must be a positive integer")
        if type(graded) is not int or not 0 <= graded <= required:
            raise InputError(f"{where} goals_graded must be from 0 to goals_required")
        if type(passed) is not int or not 0 <= passed <= graded:
            raise InputError(f"{where} goals_passed must be from 0 to goals_graded")

        is_passed = graded == required and passed == required
        if type(row.get("passed")) is not bool or row["passed"] != is_passed:
            raise InputError(f"{where} passed must match the reported goal counts")
        gap = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if is_passed:
            if gap is not None or failure_summary is not None:
                raise InputError(f"{where} passed scenarios must not include gap fields")
            fulfilled += 1
        else:
            if not isinstance(gap, str) or gap not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a supported failed-scenario label")
            if (
                not isinstance(failure_summary, str)
                or not failure_summary.strip()
                or len(failure_summary) > 10_000
            ):
                raise InputError(
                    f"{where} failure_summary must contain 1 to 10000 characters"
                )
            if gap == "goal_shortfall" and passed >= required:
                raise InputError(f"{where} goal_shortfall requires fewer passed goals than required")
            if gap in {"sim_harness_error", "persona_dropout"} and graded >= required:
                raise InputError(f"{where} {gap} requires incomplete goal grading")

        scenarios.append({
            "scenario_id": scenario_id,
            "goals_required": required,
            "goals_graded": graded,
            "goals_passed": passed,
            "passed": is_passed,
            "gap_verdict": gap,
        })

    expected = {
        "gate_verdict": "pass" if fulfilled == len(scenarios) else "fail",
        "scenario_count": len(scenarios),
        "scenarios_fulfilled": fulfilled,
        "goal_shortfall_count": len(scenarios) - fulfilled,
    }
    for key, expected_value in expected.items():
        actual = summary.get(key)
        if type(expected_value) is int:
            valid = type(actual) is int and actual == expected_value
        else:
            valid = actual == expected_value
        if not valid:
            raise InputError(f"Future AGI portable summary summary.{key} does not match scenario results")
    return {"run_id": run_id, "summary": expected, "scenarios": scenarios}


def relai_audit_from_futureagi_summary(report: Any) -> dict[str, Any]:
    """Build a privacy-preserving audit from a validated portable rollup."""
    validated = load_futureagi_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for index, row in enumerate(validated["scenarios"], start=1):
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        findings.append({
            "id": f"fagi_{index}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"futureagi:{gap}",
            "confidence": "medium",
            "mechanism": (
                "Future AGI portable simulation rollup reports an incomplete scenario; "
                "TraceBench does not verify the original trace or judge agent quality."
            ),
            "excerpts": [{
                "role": "scenario_evidence",
                "redacted_text": (
                    f"scenario_index={index}; gap={gap}; "
                    f"required={row['goals_required']}; graded={row['goals_graded']}; "
                    f"passed={row['goals_passed']}"
                ),
            }],
            "source": "tracebench.futureagi-discover-import",
        })
        if len(findings) >= _MAX_FINDINGS:
            break

    run_key = hashlib.sha256(validated["run_id"].encode("utf-8")).hexdigest()[:16]
    summary = validated["summary"]
    return {
        "schema_version": 1,
        "producer": "tracebench.futureagi-discover-import",
        "benchmark_id": f"futureagi:{run_key}",
        "gate_status": summary["gate_verdict"],
        "relai_discover_hint": (
            "Import a portable Future AGI simulation rollup. The audit checks the reported "
            "scenario counts and omits labels and free-text failure summaries."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }
