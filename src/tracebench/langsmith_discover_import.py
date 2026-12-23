"""Import portable LangSmith evaluator eval rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LS_SCHEMA = "langsmith.evaluator_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "evaluator_missing",
    "inconclusive",
})


def load_langsmith_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("langsmith portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("langsmith portable summary schema_version must be 1")
    report_schema = value.get("ls_schema", _LS_SCHEMA)
    if report_schema != _LS_SCHEMA:
        raise InputError(f"langsmith portable summary ls_schema must be {_LS_SCHEMA!r}")
    run_id = value.get("run_id")
    project_name = value.get("project_name")
    dataset_name = value.get("dataset_name")
    experiment_name = value.get("experiment_name")
    for label, field in (
        ("run_id", run_id),
        ("project_name", project_name),
        ("dataset_name", dataset_name),
        ("experiment_name", experiment_name),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"langsmith portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("langsmith portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("langsmith portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("langsmith portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("evaluator_count", "evaluators_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"langsmith portable summary summary.{key} must be a non-negative int")
    evaluator_count = summary["evaluator_count"]
    evaluators_passed = summary["evaluators_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("evaluator_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("langsmith portable summary evaluator_results must be a non-empty array")
    if len(raw_rows) != evaluator_count:
        raise InputError("langsmith portable summary evaluator_results length must match summary.evaluator_count")
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"langsmith portable summary evaluator_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        evaluator_key = row.get("evaluator_key")
        examples_required = row.get("examples_required")
        examples_observed = row.get("examples_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(evaluator_key, str) or not evaluator_key.strip():
            raise InputError(f"{where} evaluator_key must be a non-empty string")
        if evaluator_key in seen:
            raise InputError(f"duplicate evaluator_key {evaluator_key!r}")
        seen.add(evaluator_key)
        if type(examples_required) is not int or examples_required < 1:
            raise InputError(f"{where} examples_required must be a positive int")
        if type(examples_observed) is not int or examples_observed < 0:
            raise InputError(f"{where} examples_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if examples_observed > examples_required or pass_count > examples_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // examples_observed if examples_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/examples_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = examples_observed == examples_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match dataset example coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed cases must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and examples_observed >= examples_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "evaluator_key": evaluator_key.strip(),
            "examples_required": examples_required,
            "examples_observed": examples_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        cases.append(entry)
    if passed_seen != evaluators_passed:
        raise InputError("langsmith portable summary evaluators_passed must match passed evaluator rows")
    expected_shortfall = evaluator_count - evaluators_passed
    if shortfall_count != expected_shortfall:
        raise InputError("langsmith portable summary coverage_shortfall_count must equal failed evaluators")
    should_fail = evaluators_passed != evaluator_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("langsmith portable summary gate_verdict pass requires every evaluator covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("langsmith portable summary gate_verdict fail requires evaluator gaps")
    return {
        "run_id": run_id.strip(),
        "project_name": project_name.strip(),
        "dataset_name": dataset_name.strip(),
        "experiment_name": experiment_name.strip(),
        "ls_schema": _LS_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "evaluator_count": evaluator_count,
            "evaluators_passed": evaluators_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "evaluator_results": cases,
    }


def relai_audit_from_langsmith_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_langsmith_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["evaluator_results"]:
        if row["passed"]:
            continue
        name = row["evaluator_key"]
        findings.append({
            "id": f"ls_{name}"[:80],
            "kind": "risk",
            "pattern": f"langsmith:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable langsmith.evaluator_rollup/v1 from LangSmith dataset evaluator distill; "
                "no LangSmith API or live ingest in TraceBench CI."
            ),
            "excerpts": [{
                "role": "evaluator_example_gap",
                "redacted_text": (
                    f"project={validated['project_name']}; dataset={validated['dataset_name']}; "
                    f"rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['examples_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.langsmith-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"langsmith portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.langsmith-discover-import",
        "benchmark_id": (
            f"langsmith:{validated['project_name']}:{validated['dataset_name']}:"
            f"{validated['experiment_name']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LangSmith evaluator log gaps before ship; "
            "each evaluator needs full example window and pass-rate floor — not one lucky batch."
        ),
        "findings": findings,
    }