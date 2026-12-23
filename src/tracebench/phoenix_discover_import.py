"""Import portable Phoenix playground evaluator rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PHX_SCHEMA = "phoenix.playground_eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "evaluator_missing",
    "inconclusive",
})


def load_phoenix_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("phoenix portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("phoenix portable summary schema_version must be 1")
    report_schema = value.get("phx_schema", _PHX_SCHEMA)
    if report_schema != _PHX_SCHEMA:
        raise InputError(f"phoenix portable summary phx_schema must be {_PHX_SCHEMA!r}")
    run_id = value.get("run_id")
    experiment_name = value.get("experiment_name")
    project_name = value.get("project_name")
    for label, field in (("run_id", run_id), ("experiment_name", experiment_name), ("project_name", project_name)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"phoenix portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("phoenix portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("phoenix portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("phoenix portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("evaluator_count", "evaluators_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"phoenix portable summary summary.{key} must be a non-negative int")
    evaluator_count = summary["evaluator_count"]
    evaluators_passed = summary["evaluators_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("evaluator_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("phoenix portable summary evaluator_results must be a non-empty array")
    if len(raw_rows) != evaluator_count:
        raise InputError("phoenix portable summary evaluator_results length must match summary.evaluator_count")
    evaluators: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"phoenix portable summary evaluator_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        evaluator_name = row.get("evaluator_name")
        spans_required = row.get("spans_required")
        spans_observed = row.get("spans_observed")
        correct_count = row.get("correct_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(evaluator_name, str) or not evaluator_name.strip():
            raise InputError(f"{where} evaluator_name must be a non-empty string")
        if evaluator_name in seen:
            raise InputError(f"duplicate evaluator_name {evaluator_name!r}")
        seen.add(evaluator_name)
        if type(spans_required) is not int or spans_required < 1:
            raise InputError(f"{where} spans_required must be a positive int")
        if type(spans_observed) is not int or spans_observed < 0:
            raise InputError(f"{where} spans_observed must be a non-negative int")
        if type(correct_count) is not int or correct_count < 0:
            raise InputError(f"{where} correct_count must be a non-negative int")
        if spans_observed > spans_required or correct_count > spans_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * correct_count) // spans_observed if spans_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match correct_count/spans_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = spans_observed == spans_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match playground evaluator coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed evaluators must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and spans_observed >= spans_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "evaluator_name": evaluator_name.strip(),
            "spans_required": spans_required,
            "spans_observed": spans_observed,
            "correct_count": correct_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        evaluators.append(entry)
    if passed_seen != evaluators_passed:
        raise InputError("phoenix portable summary evaluators_passed must match passed evaluator rows")
    expected_shortfall = evaluator_count - evaluators_passed
    if shortfall_count != expected_shortfall:
        raise InputError("phoenix portable summary coverage_shortfall_count must equal failed evaluators")
    should_fail = evaluators_passed != evaluator_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("phoenix portable summary gate_verdict pass requires every evaluator covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("phoenix portable summary gate_verdict fail requires evaluator gaps")
    return {
        "run_id": run_id.strip(),
        "experiment_name": experiment_name.strip(),
        "project_name": project_name.strip(),
        "phx_schema": _PHX_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "evaluator_count": evaluator_count,
            "evaluators_passed": evaluators_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "evaluator_results": evaluators,
    }


def relai_audit_from_phoenix_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_phoenix_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["evaluator_results"]:
        if row["passed"]:
            continue
        name = row["evaluator_name"]
        findings.append({
            "id": f"phx_{name}"[:80],
            "kind": "risk",
            "pattern": f"phoenix:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable phoenix.playground_eval_rollup/v1 from Arize Phoenix playground distill; "
                "no Phoenix API or live tracing traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "playground_evaluator_gap",
                "redacted_text": (
                    f"experiment={validated['experiment_name']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['correct_count']}/{row['spans_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.phoenix-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"phoenix portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.phoenix-discover-import",
        "benchmark_id": (
            f"phoenix:{validated['experiment_name']}:{validated['project_name']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Phoenix playground evaluator coverage gaps before ship; "
            "each span evaluator needs full annotation window and pass-rate floor — not one lucky trace batch."
        ),
        "findings": findings,
    }