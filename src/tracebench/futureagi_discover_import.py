"""Import portable Future AGI simulation rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_FAGI_SCHEMA = "futureagi.sim_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "goal_shortfall",
    "sim_harness_error",
    "persona_dropout",
    "guardrail_block",
    "inconclusive",
})


def load_futureagi_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("futureagi portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("futureagi portable summary schema_version must be 1")
    report_schema = value.get("fagi_schema", _FAGI_SCHEMA)
    if report_schema != _FAGI_SCHEMA:
        raise InputError(f"futureagi portable summary fagi_schema must be {_FAGI_SCHEMA!r}")
    run_id = value.get("run_id")
    simulation_label = value.get("simulation_label")
    agent_label = value.get("agent_label")
    for label, field in (
        ("run_id", run_id),
        ("simulation_label", simulation_label),
        ("agent_label", agent_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"futureagi portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("futureagi portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("futureagi portable summary summary.gate_verdict must be pass or fail")
    for key in ("scenario_count", "scenarios_fulfilled", "goal_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"futureagi portable summary summary.{key} must be a non-negative int")
    scenario_count = summary["scenario_count"]
    scenarios_fulfilled = summary["scenarios_fulfilled"]
    shortfall_count = summary["goal_shortfall_count"]
    raw_scenarios = value.get("scenario_results")
    if not isinstance(raw_scenarios, list) or not raw_scenarios:
        raise InputError("futureagi portable summary scenario_results must be a non-empty array")
    if len(raw_scenarios) != scenario_count:
        raise InputError("futureagi portable summary scenario_results length must match summary.scenario_count")
    scenarios: list[dict[str, Any]] = []
    seen: set[str] = set()
    fulfilled_seen = 0
    for index, row in enumerate(raw_scenarios, start=1):
        where = f"futureagi portable summary scenario_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        scenario_id = row.get("scenario_id")
        goals_required = row.get("goals_required")
        goals_graded = row.get("goals_graded")
        goals_passed = row.get("goals_passed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise InputError(f"{where} scenario_id must be a non-empty string")
        if scenario_id in seen:
            raise InputError(f"duplicate scenario_id {scenario_id!r}")
        seen.add(scenario_id)
        if type(goals_required) is not int or goals_required < 1:
            raise InputError(f"{where} goals_required must be a positive int")
        if type(goals_graded) is not int or goals_graded < 0:
            raise InputError(f"{where} goals_graded must be a non-negative int")
        if type(goals_passed) is not int or goals_passed < 0:
            raise InputError(f"{where} goals_passed must be a non-negative int")
        if goals_graded > goals_required or goals_passed > goals_graded:
            raise InputError(f"{where} goal counts must satisfy passed <= graded <= required")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = goals_passed == goals_required and goals_graded == goals_required
        if passed != should_pass:
            raise InputError(f"{where} passed must match goal-by-goal simulation contract")
        if passed:
            fulfilled_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed scenarios must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "goal_shortfall" and goals_passed >= goals_required:
                raise InputError(f"{where} goal_shortfall requires passed goals below required")
            if gap_verdict in {"sim_harness_error", "persona_dropout"} and goals_graded >= goals_required:
                raise InputError(f"{where} {gap_verdict} requires graded goals below required")
        entry: dict[str, Any] = {
            "scenario_id": scenario_id.strip(),
            "goals_required": goals_required,
            "goals_graded": goals_graded,
            "goals_passed": goals_passed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        scenarios.append(entry)
    if fulfilled_seen != scenarios_fulfilled:
        raise InputError("futureagi portable summary scenarios_fulfilled must match passed scenario rows")
    expected_shortfall = scenario_count - scenarios_fulfilled
    if shortfall_count != expected_shortfall:
        raise InputError("futureagi portable summary goal_shortfall_count must equal failed scenarios")
    should_fail = scenarios_fulfilled != scenario_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("futureagi portable summary gate_verdict pass requires every simulated scenario fulfilled")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("futureagi portable summary gate_verdict fail requires simulation gaps")
    return {
        "run_id": run_id.strip(),
        "simulation_label": simulation_label.strip(),
        "agent_label": agent_label.strip(),
        "fagi_schema": _FAGI_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "scenario_count": scenario_count,
            "scenarios_fulfilled": scenarios_fulfilled,
            "goal_shortfall_count": shortfall_count,
        },
        "scenario_results": scenarios,
    }


def relai_audit_from_futureagi_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_futureagi_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["scenario_results"]:
        if row["passed"]:
            continue
        scenario_id = row["scenario_id"]
        findings.append({
            "id": f"fagi_{scenario_id}"[:80],
            "kind": "risk",
            "pattern": f"futureagi:{row['gap_verdict']}:{scenario_id}",
            "confidence": "high",
            "mechanism": (
                "Portable futureagi.sim_rollup/v1 from Future AGI simulate-sdk distill; "
                "no live simulation cluster or gateway traffic executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "sim_goal_gap",
                "redacted_text": (
                    f"sim={validated['simulation_label']}; goals={row['goals_passed']}/{row['goals_required']}; "
                    f"{row['failure_summary'][:120]}"
                )[:200],
            }],
            "source": "tracebench.futureagi-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"futureagi portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.futureagi-discover-import",
        "benchmark_id": (
            f"futureagi:{validated['simulation_label']}:{validated['agent_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Future AGI simulation goal gaps before ship; "
            "each persona scenario must grade every goal — not a single passing eval on the happy path."
        ),
        "findings": findings,
    }