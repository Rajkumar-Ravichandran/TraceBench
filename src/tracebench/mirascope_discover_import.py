"""Import portable Mirascope decorated-call rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MIRASCOPE_SCHEMA = "mirascope.call_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "call_shortfall",
    "parse_fail_spike",
    "budget_ceiling",
    "inconclusive",
})


def load_mirascope_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("mirascope portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("mirascope portable summary schema_version must be 1")
    report_schema = value.get("mirascope_schema", _MIRASCOPE_SCHEMA)
    if report_schema != _MIRASCOPE_SCHEMA:
        raise InputError(
            f"mirascope portable summary mirascope_schema must be {_MIRASCOPE_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    app_id = value.get("app_id")
    provider = value.get("provider")
    model_id = value.get("model_id")
    for label, field in (
        ("run_id", run_id),
        ("app_id", app_id),
        ("provider", provider),
        ("model_id", model_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"mirascope portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("mirascope portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("mirascope portable summary summary.gate_verdict must be pass or fail")
    max_parse_failures = summary.get("max_parse_failures", 0)
    max_retry_budget_hits = summary.get("max_retry_budget_hits", 2)
    if type(max_parse_failures) is not int or max_parse_failures < 0:
        raise InputError(
            "mirascope portable summary summary.max_parse_failures must be a non-negative int"
        )
    if type(max_retry_budget_hits) is not int or max_retry_budget_hits < 0:
        raise InputError(
            "mirascope portable summary summary.max_retry_budget_hits must be a non-negative int"
        )
    for key in ("call_count", "calls_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"mirascope portable summary summary.{key} must be a non-negative int")
    call_count = summary["call_count"]
    calls_passed = summary["calls_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("call_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("mirascope portable summary call_results must be a non-empty array")
    if len(raw_rows) != call_count:
        raise InputError(
            "mirascope portable summary call_results length must match summary.call_count"
        )
    calls: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"mirascope portable summary call_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        call_key = row.get("call_key")
        calls_required = row.get("calls_required")
        calls_executed = row.get("calls_executed")
        parse_failures = row.get("parse_failures")
        retry_budget_hits = row.get("retry_budget_hits")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(call_key, str) or not call_key.strip():
            raise InputError(f"{where} call_key must be a non-empty string")
        if call_key in seen:
            raise InputError(f"duplicate call_key {call_key!r}")
        seen.add(call_key)
        if type(calls_required) is not int or calls_required < 1:
            raise InputError(f"{where} calls_required must be a positive int")
        if type(calls_executed) is not int or calls_executed < 0:
            raise InputError(f"{where} calls_executed must be a non-negative int")
        if type(parse_failures) is not int or parse_failures < 0:
            raise InputError(f"{where} parse_failures must be a non-negative int")
        if type(retry_budget_hits) is not int or retry_budget_hits < 0:
            raise InputError(f"{where} retry_budget_hits must be a non-negative int")
        if calls_executed > calls_required:
            raise InputError(f"{where} calls_executed cannot exceed calls_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            calls_executed == calls_required
            and parse_failures <= max_parse_failures
            and retry_budget_hits <= max_retry_budget_hits
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Mirascope decorated-call contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed calls must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "call_shortfall" and calls_executed >= calls_required:
                raise InputError(
                    f"{where} call_shortfall requires calls_executed < calls_required"
                )
            if gap_verdict == "parse_fail_spike" and not (
                calls_executed == calls_required and parse_failures > max_parse_failures
            ):
                raise InputError(
                    f"{where} parse_fail_spike requires full call coverage with "
                    "parse_failures above max_parse_failures"
                )
            if gap_verdict == "budget_ceiling" and retry_budget_hits <= max_retry_budget_hits:
                raise InputError(
                    f"{where} budget_ceiling requires retry_budget_hits above max_retry_budget_hits"
                )
        entry: dict[str, Any] = {
            "call_key": call_key.strip(),
            "calls_required": calls_required,
            "calls_executed": calls_executed,
            "parse_failures": parse_failures,
            "retry_budget_hits": retry_budget_hits,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        calls.append(entry)
    if passed_seen != calls_passed:
        raise InputError(
            "mirascope portable summary calls_passed must match passed call rows"
        )
    expected_shortfall = call_count - calls_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "mirascope portable summary coverage_shortfall_count must equal failed calls"
        )
    should_fail = calls_passed != call_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "mirascope portable summary gate_verdict pass requires every decorated call exercised"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("mirascope portable summary gate_verdict fail requires call gaps")
    return {
        "run_id": run_id.strip(),
        "app_id": app_id.strip(),
        "provider": provider.strip(),
        "model_id": model_id.strip(),
        "mirascope_schema": _MIRASCOPE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_parse_failures": max_parse_failures,
            "max_retry_budget_hits": max_retry_budget_hits,
            "call_count": call_count,
            "calls_passed": calls_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "call_results": calls,
    }


def relai_audit_from_mirascope_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_mirascope_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_parse = validated["summary"]["max_parse_failures"]
    max_retry = validated["summary"]["max_retry_budget_hits"]
    for row in validated["call_results"]:
        if row["passed"]:
            continue
        key = row["call_key"]
        findings.append({
            "id": f"mirascope_{key}"[:80],
            "kind": "risk",
            "pattern": f"mirascope:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable mirascope.call_rollup/v1 from Mirascope decorated-call run distill; "
                "no live Mirascope traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "decorated_call_gap",
                "redacted_text": (
                    f"app={validated['app_id']}; provider={validated['provider']}; "
                    f"model={validated['model_id'][:24]}; "
                    f"calls={row['calls_executed']}/{row['calls_required']}; "
                    f"parse_failures={row['parse_failures']}/{max_parse}; "
                    f"retries={row['retry_budget_hits']}/{max_retry}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.mirascope-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"mirascope portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.mirascope-discover-import",
        "benchmark_id": (
            f"mirascope:{validated['app_id']}:{validated['provider']}:"
            f"{validated['model_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Mirascope per-decorated-call coverage before ship; each @call needs "
            "full call budget, zero parse-failure spike, and retry-budget ceiling — "
            "not Semantic Kernel plugin-function invokes or Instructor field validation."
        ),
        "findings": findings,
    }