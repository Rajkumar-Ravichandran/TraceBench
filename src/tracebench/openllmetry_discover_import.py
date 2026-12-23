"""Import portable OpenLLMetry instrumentation-span metric rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_OLM_SCHEMA = "openllmetry.gen_ai_eval_span_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "eval_coverage_floor",
    "sample_shortfall",
    "instrumentation_missing",
    "inconclusive",
})


def load_openllmetry_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("openllmetry portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("openllmetry portable summary schema_version must be 1")
    report_schema = value.get("olm_schema", _OLM_SCHEMA)
    if report_schema != _OLM_SCHEMA:
        raise InputError(f"openllmetry portable summary olm_schema must be {_OLM_SCHEMA!r}")
    run_id = value.get("run_id")
    service_name = value.get("service_name")
    otel_tracer_label = value.get("otel_tracer_label")
    for label, field in (
        ("run_id", run_id),
        ("service_name", service_name),
        ("otel_tracer_label", otel_tracer_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"openllmetry portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("openllmetry portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("openllmetry portable summary summary.gate_verdict must be pass or fail")
    min_eval_coverage_rate_milli = summary.get("min_eval_coverage_rate_milli", 850)
    if type(min_eval_coverage_rate_milli) is not int or min_eval_coverage_rate_milli < 0 or min_eval_coverage_rate_milli > 1000:
        raise InputError("openllmetry portable summary summary.min_eval_coverage_rate_milli must be 0-1000")
    for key in ("instrumentation_count", "instrumentations_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"openllmetry portable summary summary.{key} must be a non-negative int")
    instrumentation_count = summary["instrumentation_count"]
    instrumentations_passed = summary["instrumentations_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("instrumentation_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("openllmetry portable summary instrumentation_results must be a non-empty array")
    if len(raw_rows) != instrumentation_count:
        raise InputError("openllmetry portable summary instrumentation_results length must match summary.instrumentation_count")
    instrumentations: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"openllmetry portable summary instrumentation_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        instrumentation_key = row.get("instrumentation_key")
        spans_required = row.get("spans_required")
        spans_observed = row.get("spans_observed")
        eval_span_count = row.get("eval_span_count")
        eval_coverage_rate_milli = row.get("eval_coverage_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(instrumentation_key, str) or not instrumentation_key.strip():
            raise InputError(f"{where} instrumentation_key must be a non-empty string")
        if instrumentation_key in seen:
            raise InputError(f"duplicate instrumentation_key {instrumentation_key!r}")
        seen.add(instrumentation_key)
        if type(spans_required) is not int or spans_required < 1:
            raise InputError(f"{where} spans_required must be a positive int")
        if type(spans_observed) is not int or spans_observed < 0:
            raise InputError(f"{where} spans_observed must be a non-negative int")
        if type(eval_span_count) is not int or eval_span_count < 0:
            raise InputError(f"{where} eval_span_count must be a non-negative int")
        if spans_observed > spans_required or eval_span_count > spans_observed:
            raise InputError(f"{where} run counts must satisfy eval_span <= observed <= required")
        if type(eval_coverage_rate_milli) is not int or eval_coverage_rate_milli < 0 or eval_coverage_rate_milli > 1000:
            raise InputError(f"{where} eval_coverage_rate_milli must be 0-1000")
        expected_rate = (1000 * eval_span_count) // spans_observed if spans_observed else 0
        if eval_coverage_rate_milli != expected_rate:
            raise InputError(f"{where} eval_coverage_rate_milli must match eval_span_count/spans_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = spans_observed == spans_required and eval_coverage_rate_milli >= min_eval_coverage_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match instrumentation-span metric coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed instrumentations must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and spans_observed >= spans_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "eval_coverage_floor" and eval_coverage_rate_milli >= min_eval_coverage_rate_milli:
                raise InputError(f"{where} eval_coverage_floor requires rate below floor")
        entry: dict[str, Any] = {
            "instrumentation_key": instrumentation_key.strip(),
            "spans_required": spans_required,
            "spans_observed": spans_observed,
            "eval_span_count": eval_span_count,
            "eval_coverage_rate_milli": eval_coverage_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        instrumentations.append(entry)
    if passed_seen != instrumentations_passed:
        raise InputError("openllmetry portable summary instrumentations_passed must match passed instrumentation rows")
    expected_shortfall = instrumentation_count - instrumentations_passed
    if shortfall_count != expected_shortfall:
        raise InputError("openllmetry portable summary coverage_shortfall_count must equal failed instrumentations")
    should_fail = instrumentations_passed != instrumentation_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("openllmetry portable summary gate_verdict pass requires every instrumentation covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("openllmetry portable summary gate_verdict fail requires instrumentation gaps")
    return {
        "run_id": run_id.strip(),
        "service_name": service_name.strip(),
        "otel_tracer_label": otel_tracer_label.strip(),
        "olm_schema": _OLM_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_eval_coverage_rate_milli": min_eval_coverage_rate_milli,
            "instrumentation_count": instrumentation_count,
            "instrumentations_passed": instrumentations_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "instrumentation_results": instrumentations,
    }


def relai_audit_from_openllmetry_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_openllmetry_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_eval_coverage_rate_milli"]
    for row in validated["instrumentation_results"]:
        if row["passed"]:
            continue
        name = row["instrumentation_key"]
        findings.append({
            "id": f"olm_{name}"[:80],
            "kind": "risk",
            "pattern": f"openllmetry:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable openllmetry.gen_ai_eval_span_rollup/v1 from OpenLLMetry OTel instrumentation-span distill; "
                "no OpenLLMetry API or live collector traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gen_ai_eval_span_gap",
                "redacted_text": (
                    f"service={validated['service_name']}; rate={row['eval_coverage_rate_milli']}/{floor}; "
                    f"n={row['eval_span_count']}/{row['spans_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.openllmetry-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"openllmetry portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.openllmetry-discover-import",
        "benchmark_id": (
            f"openllmetry:{validated['service_name']}:{validated['otel_tracer_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest OpenLLMetry GenAI eval-attribute coverage gaps before ship; "
            "each instrumentation needs full span window and eval-coverage floor — not one lucky trace batch."
        ),
        "findings": findings,
    }