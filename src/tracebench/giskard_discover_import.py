"""Import portable Giskard v3 checks suite rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_GSK_SCHEMA = "giskard.checks_suite_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "check_fail",
    "scenario_error",
    "judge_timeout",
    "inconclusive",
})


def load_giskard_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("giskard portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("giskard portable summary schema_version must be 1")
    report_schema = value.get("gsk_schema", _GSK_SCHEMA)
    if report_schema != _GSK_SCHEMA:
        raise InputError(f"giskard portable summary gsk_schema must be {_GSK_SCHEMA!r}")
    run_id = value.get("run_id")
    suite_label = value.get("suite_label")
    target_label = value.get("target_label")
    for label, field in (("run_id", run_id), ("suite_label", suite_label), ("target_label", target_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"giskard portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("giskard portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("giskard portable summary summary.gate_verdict must be pass or fail")
    for key in ("scenario_count", "scenarios_passed", "scenario_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"giskard portable summary summary.{key} must be a non-negative int")
    scenario_count = summary["scenario_count"]
    scenarios_passed = summary["scenarios_passed"]
    shortfall_count = summary["scenario_shortfall_count"]
    raw_scenarios = value.get("scenario_results")
    if not isinstance(raw_scenarios, list) or not raw_scenarios:
        raise InputError("giskard portable summary scenario_results must be a non-empty array")
    if len(raw_scenarios) != scenario_count:
        raise InputError("giskard portable summary scenario_results length must match summary.scenario_count")
    scenarios: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_scenarios, start=1):
        where = f"giskard portable summary scenario_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        scenario_id = row.get("scenario_id")
        checks_required = row.get("checks_required")
        checks_executed = row.get("checks_executed")
        checks_passed = row.get("checks_passed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise InputError(f"{where} scenario_id must be a non-empty string")
        if scenario_id in seen:
            raise InputError(f"duplicate scenario_id {scenario_id!r}")
        seen.add(scenario_id)
        if type(checks_required) is not int or checks_required < 1:
            raise InputError(f"{where} checks_required must be a positive int")
        if type(checks_executed) is not int or checks_executed < 0:
            raise InputError(f"{where} checks_executed must be a non-negative int")
        if type(checks_passed) is not int or checks_passed < 0:
            raise InputError(f"{where} checks_passed must be a non-negative int")
        if checks_executed > checks_required or checks_passed > checks_executed:
            raise InputError(f"{where} check counts must satisfy passed <= executed <= required")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = checks_passed == checks_required and checks_executed == checks_required
        if passed != should_pass:
            raise InputError(f"{where} passed must match full checks suite contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed scenarios must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "scenario_error" and checks_executed >= checks_required:
                raise InputError(f"{where} scenario_error requires executed < required")
            if gap_verdict == "check_fail" and checks_passed >= checks_required:
                raise InputError(f"{where} check_fail requires passed checks below required")
        entry: dict[str, Any] = {
            "scenario_id": scenario_id.strip(),
            "checks_required": checks_required,
            "checks_executed": checks_executed,
            "checks_passed": checks_passed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        scenarios.append(entry)
    if passed_seen != scenarios_passed:
        raise InputError("giskard portable summary scenarios_passed must match passed scenario rows")
    expected_shortfall = scenario_count - scenarios_passed
    if shortfall_count != expected_shortfall:
        raise InputError("giskard portable summary scenario_shortfall_count must equal failed scenarios")
    should_fail = scenarios_passed != scenario_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("giskard portable summary gate_verdict pass requires every scenario fully green")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("giskard portable summary gate_verdict fail requires scenario gaps")
    return {
        "run_id": run_id.strip(),
        "suite_label": suite_label.strip(),
        "target_label": target_label.strip(),
        "gsk_schema": _GSK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "scenario_count": scenario_count,
            "scenarios_passed": scenarios_passed,
            "scenario_shortfall_count": shortfall_count,
        },
        "scenario_results": scenarios,
    }


def relai_audit_from_giskard_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_giskard_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["scenario_results"]:
        if row["passed"]:
            continue
        scenario_id = row["scenario_id"]
        findings.append({
            "id": f"gsk_{scenario_id}"[:80],
            "kind": "risk",
            "pattern": f"giskard:{row['gap_verdict']}:{scenario_id}",
            "confidence": "high",
            "mechanism": (
                "Portable giskard.checks_suite_rollup/v1 from Giskard v3 Checks suite distill; "
                "no live LLM judges or vulnerability_scan traffic executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "checks_suite_gap",
                "redacted_text": (
                    f"suite={validated['suite_label']}; passed={row['checks_passed']}/{row['checks_required']}; "
                    f"{row['failure_summary'][:120]}"
                )[:200],
            }],
            "source": "tracebench.giskard-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"giskard portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.giskard-discover-import",
        "benchmark_id": (
            f"giskard:{validated['suite_label']}:{validated['target_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Giskard v3 Checks suite gaps before agent ship; "
            "every scenario must pass all checks — not a single lucky Groundedness pass."
        ),
        "findings": findings,
    }