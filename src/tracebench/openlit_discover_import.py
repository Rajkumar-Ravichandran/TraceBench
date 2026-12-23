"""Import portable OpenLit guardrail-span metric rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_OL_SCHEMA = "openlit.guardrail_span_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "guardrail_missing",
    "inconclusive",
})


def load_openlit_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("openlit portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("openlit portable summary schema_version must be 1")
    report_schema = value.get("ol_schema", _OL_SCHEMA)
    if report_schema != _OL_SCHEMA:
        raise InputError(f"openlit portable summary ol_schema must be {_OL_SCHEMA!r}")
    run_id = value.get("run_id")
    service_name = value.get("service_name")
    otel_scope_label = value.get("otel_scope_label")
    for label, field in (
        ("run_id", run_id),
        ("service_name", service_name),
        ("otel_scope_label", otel_scope_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"openlit portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("openlit portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("openlit portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("openlit portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("guardrail_count", "guardrails_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"openlit portable summary summary.{key} must be a non-negative int")
    guardrail_count = summary["guardrail_count"]
    guardrails_passed = summary["guardrails_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("guardrail_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("openlit portable summary guardrail_results must be a non-empty array")
    if len(raw_rows) != guardrail_count:
        raise InputError("openlit portable summary guardrail_results length must match summary.guardrail_count")
    guardrails: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"openlit portable summary guardrail_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        guardrail_name = row.get("guardrail_name")
        spans_required = row.get("spans_required")
        spans_observed = row.get("spans_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(guardrail_name, str) or not guardrail_name.strip():
            raise InputError(f"{where} guardrail_name must be a non-empty string")
        if guardrail_name in seen:
            raise InputError(f"duplicate guardrail_name {guardrail_name!r}")
        seen.add(guardrail_name)
        if type(spans_required) is not int or spans_required < 1:
            raise InputError(f"{where} spans_required must be a positive int")
        if type(spans_observed) is not int or spans_observed < 0:
            raise InputError(f"{where} spans_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if spans_observed > spans_required or pass_count > spans_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // spans_observed if spans_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/spans_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = spans_observed == spans_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match guardrail-span metric coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed guardrails must not include gap fields")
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
            "guardrail_name": guardrail_name.strip(),
            "spans_required": spans_required,
            "spans_observed": spans_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        guardrails.append(entry)
    if passed_seen != guardrails_passed:
        raise InputError("openlit portable summary guardrails_passed must match passed guardrail rows")
    expected_shortfall = guardrail_count - guardrails_passed
    if shortfall_count != expected_shortfall:
        raise InputError("openlit portable summary coverage_shortfall_count must equal failed guardrails")
    should_fail = guardrails_passed != guardrail_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("openlit portable summary gate_verdict pass requires every guardrail covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("openlit portable summary gate_verdict fail requires guardrail gaps")
    return {
        "run_id": run_id.strip(),
        "service_name": service_name.strip(),
        "otel_scope_label": otel_scope_label.strip(),
        "ol_schema": _OL_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "guardrail_count": guardrail_count,
            "guardrails_passed": guardrails_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "guardrail_results": guardrails,
    }


def relai_audit_from_openlit_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_openlit_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["guardrail_results"]:
        if row["passed"]:
            continue
        name = row["guardrail_name"]
        findings.append({
            "id": f"ol_{name}"[:80],
            "kind": "risk",
            "pattern": f"openlit:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable openlit.guardrail_span_rollup/v1 from OpenLit OTel guardrail-span distill; "
                "no OpenLit API or live collector traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "guardrail_span_gap",
                "redacted_text": (
                    f"service={validated['service_name']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['spans_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.openlit-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"openlit portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.openlit-discover-import",
        "benchmark_id": (
            f"openlit:{validated['service_name']}:{validated['otel_scope_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest OpenLit guardrail-span coverage gaps before ship; "
            "each OTel-scoped guardrail needs full span window and pass-rate floor — not one lucky trace batch."
        ),
        "findings": findings,
    }