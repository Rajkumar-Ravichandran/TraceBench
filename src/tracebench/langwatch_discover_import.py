"""Import portable LangWatch scenario suite rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LW_SCHEMA = "langwatch.scenario_suite_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "criterion_missing",
    "inconclusive",
})


def load_langwatch_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("langwatch portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("langwatch portable summary schema_version must be 1")
    report_schema = value.get("lw_schema", _LW_SCHEMA)
    if report_schema != _LW_SCHEMA:
        raise InputError(f"langwatch portable summary lw_schema must be {_LW_SCHEMA!r}")
    run_id = value.get("run_id")
    suite_label = value.get("suite_label")
    agent_label = value.get("agent_label")
    for label, field in (("run_id", run_id), ("suite_label", suite_label), ("agent_label", agent_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"langwatch portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("langwatch portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("langwatch portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("langwatch portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("criterion_count", "criteria_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"langwatch portable summary summary.{key} must be a non-negative int")
    criterion_count = summary["criterion_count"]
    criteria_passed = summary["criteria_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("criterion_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("langwatch portable summary criterion_results must be a non-empty array")
    if len(raw_rows) != criterion_count:
        raise InputError("langwatch portable summary criterion_results length must match summary.criterion_count")
    criteria: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"langwatch portable summary criterion_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        criterion_name = row.get("criterion_name")
        runs_required = row.get("runs_required")
        runs_observed = row.get("runs_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(criterion_name, str) or not criterion_name.strip():
            raise InputError(f"{where} criterion_name must be a non-empty string")
        if criterion_name in seen:
            raise InputError(f"duplicate criterion_name {criterion_name!r}")
        seen.add(criterion_name)
        if type(runs_required) is not int or runs_required < 1:
            raise InputError(f"{where} runs_required must be a positive int")
        if type(runs_observed) is not int or runs_observed < 0:
            raise InputError(f"{where} runs_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if runs_observed > runs_required or pass_count > runs_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // runs_observed if runs_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/runs_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = runs_observed == runs_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match scenario criterion coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed criteria must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and runs_observed >= runs_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "criterion_name": criterion_name.strip(),
            "runs_required": runs_required,
            "runs_observed": runs_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        criteria.append(entry)
    if passed_seen != criteria_passed:
        raise InputError("langwatch portable summary criteria_passed must match passed criterion rows")
    expected_shortfall = criterion_count - criteria_passed
    if shortfall_count != expected_shortfall:
        raise InputError("langwatch portable summary coverage_shortfall_count must equal failed criteria")
    should_fail = criteria_passed != criterion_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("langwatch portable summary gate_verdict pass requires every criterion covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("langwatch portable summary gate_verdict fail requires criterion gaps")
    return {
        "run_id": run_id.strip(),
        "suite_label": suite_label.strip(),
        "agent_label": agent_label.strip(),
        "lw_schema": _LW_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "criterion_count": criterion_count,
            "criteria_passed": criteria_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "criterion_results": criteria,
    }


def relai_audit_from_langwatch_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_langwatch_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["criterion_results"]:
        if row["passed"]:
            continue
        name = row["criterion_name"]
        findings.append({
            "id": f"lw_{name}"[:80],
            "kind": "risk",
            "pattern": f"langwatch:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable langwatch.scenario_suite_rollup/v1 from LangWatch agent-test distill; "
                "no LangWatch API or live simulation traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "scenario_criterion_gap",
                "redacted_text": (
                    f"suite={validated['suite_label']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['runs_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.langwatch-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"langwatch portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.langwatch-discover-import",
        "benchmark_id": (
            f"langwatch:{validated['suite_label']}:{validated['agent_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LangWatch scenario criterion coverage gaps before ship; "
            "each judge criterion needs full simulated-run window and pass-rate floor — not one lucky scenario."
        ),
        "findings": findings,
    }