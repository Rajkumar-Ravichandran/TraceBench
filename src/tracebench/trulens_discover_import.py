"""Import portable TruLens feedback-run metric rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PHX_SCHEMA = "trulens.feedback_run_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "feedback_missing",
    "inconclusive",
})


def load_trulens_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("trulens portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("trulens portable summary schema_version must be 1")
    report_schema = value.get("tl_schema", _PHX_SCHEMA)
    if report_schema != _PHX_SCHEMA:
        raise InputError(f"trulens portable summary tl_schema must be {_PHX_SCHEMA!r}")
    run_id = value.get("run_id")
    app_name = value.get("app_name")
    run_label = value.get("run_label")
    for label, field in (("run_id", run_id), ("app_name", app_name), ("run_label", run_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"trulens portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("trulens portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("trulens portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("trulens portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("feedback_count", "feedbacks_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"trulens portable summary summary.{key} must be a non-negative int")
    feedback_count = summary["feedback_count"]
    feedbacks_passed = summary["feedbacks_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("feedback_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("trulens portable summary feedback_results must be a non-empty array")
    if len(raw_rows) != feedback_count:
        raise InputError("trulens portable summary feedback_results length must match summary.feedback_count")
    feedbacks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"trulens portable summary feedback_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        feedback_name = row.get("feedback_name")
        records_required = row.get("records_required")
        records_observed = row.get("records_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(feedback_name, str) or not feedback_name.strip():
            raise InputError(f"{where} feedback_name must be a non-empty string")
        if feedback_name in seen:
            raise InputError(f"duplicate feedback_name {feedback_name!r}")
        seen.add(feedback_name)
        if type(records_required) is not int or records_required < 1:
            raise InputError(f"{where} records_required must be a positive int")
        if type(records_observed) is not int or records_observed < 0:
            raise InputError(f"{where} records_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if records_observed > records_required or pass_count > records_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // records_observed if records_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/records_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = records_observed == records_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match feedback-run metric coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed metrics must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and records_observed >= records_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "feedback_name": feedback_name.strip(),
            "records_required": records_required,
            "records_observed": records_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        feedbacks.append(entry)
    if passed_seen != feedbacks_passed:
        raise InputError("trulens portable summary feedbacks_passed must match passed metric rows")
    expected_shortfall = feedback_count - feedbacks_passed
    if shortfall_count != expected_shortfall:
        raise InputError("trulens portable summary coverage_shortfall_count must equal failed metrics")
    should_fail = feedbacks_passed != feedback_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("trulens portable summary gate_verdict pass requires every metric covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("trulens portable summary gate_verdict fail requires metric gaps")
    return {
        "run_id": run_id.strip(),
        "app_name": app_name.strip(),
        "run_label": run_label.strip(),
        "tl_schema": _PHX_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "feedback_count": feedback_count,
            "feedbacks_passed": feedbacks_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "feedback_results": feedbacks,
    }


def relai_audit_from_trulens_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_trulens_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["feedback_results"]:
        if row["passed"]:
            continue
        name = row["feedback_name"]
        findings.append({
            "id": f"tl_{name}"[:80],
            "kind": "risk",
            "pattern": f"trulens:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable trulens.feedback_run_rollup/v1 from Arize TruLens feedback-run distill; "
                "no TruLens API or live tracing traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "feedback_record_gap",
                "redacted_text": (
                    f"experiment={validated['app_name']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['records_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.trulens-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"trulens portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.trulens-discover-import",
        "benchmark_id": (
            f"trulens:{validated['app_name']}:{validated['run_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest TruLens feedback-run metric coverage gaps before ship; "
            "each span metric needs full record window and pass-rate floor — not one lucky trace batch."
        ),
        "findings": findings,
    }