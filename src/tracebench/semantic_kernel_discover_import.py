"""Import portable Semantic Kernel plugin-function invoke rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SK_SCHEMA = "semantic_kernel.plugin_invoke_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "invoke_shortfall",
    "plugin_error_spike",
    "fallback_ceiling",
    "inconclusive",
})


def load_semantic_kernel_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("semantic kernel portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("semantic kernel portable summary schema_version must be 1")
    report_schema = value.get("semantic_kernel_schema", _SK_SCHEMA)
    if report_schema != _SK_SCHEMA:
        raise InputError(
            f"semantic kernel portable summary semantic_kernel_schema must be {_SK_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    kernel_id = value.get("kernel_id")
    service_profile = value.get("service_profile")
    planner_mode = value.get("planner_mode")
    for label, field in (
        ("run_id", run_id),
        ("kernel_id", kernel_id),
        ("service_profile", service_profile),
        ("planner_mode", planner_mode),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"semantic kernel portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("semantic kernel portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError(
            "semantic kernel portable summary summary.gate_verdict must be pass or fail"
        )
    max_plugin_errors = summary.get("max_plugin_errors", 0)
    max_fallback_hits = summary.get("max_fallback_hits", 2)
    if type(max_plugin_errors) is not int or max_plugin_errors < 0:
        raise InputError(
            "semantic kernel portable summary summary.max_plugin_errors must be a non-negative int"
        )
    if type(max_fallback_hits) is not int or max_fallback_hits < 0:
        raise InputError(
            "semantic kernel portable summary summary.max_fallback_hits must be a non-negative int"
        )
    for key in ("function_count", "functions_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(
                f"semantic kernel portable summary summary.{key} must be a non-negative int"
            )
    function_count = summary["function_count"]
    functions_passed = summary["functions_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("function_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("semantic kernel portable summary function_results must be a non-empty array")
    if len(raw_rows) != function_count:
        raise InputError(
            "semantic kernel portable summary function_results length must match summary.function_count"
        )
    functions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"semantic kernel portable summary function_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        function_key = row.get("function_key")
        invokes_required = row.get("invokes_required")
        invokes_executed = row.get("invokes_executed")
        plugin_errors = row.get("plugin_errors")
        fallback_hits = row.get("fallback_hits")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(function_key, str) or not function_key.strip():
            raise InputError(f"{where} function_key must be a non-empty string")
        if function_key in seen:
            raise InputError(f"duplicate function_key {function_key!r}")
        seen.add(function_key)
        if type(invokes_required) is not int or invokes_required < 1:
            raise InputError(f"{where} invokes_required must be a positive int")
        if type(invokes_executed) is not int or invokes_executed < 0:
            raise InputError(f"{where} invokes_executed must be a non-negative int")
        if type(plugin_errors) is not int or plugin_errors < 0:
            raise InputError(f"{where} plugin_errors must be a non-negative int")
        if type(fallback_hits) is not int or fallback_hits < 0:
            raise InputError(f"{where} fallback_hits must be a non-negative int")
        if invokes_executed > invokes_required:
            raise InputError(f"{where} invokes_executed cannot exceed invokes_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            invokes_executed == invokes_required
            and plugin_errors <= max_plugin_errors
            and fallback_hits <= max_fallback_hits
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Semantic Kernel plugin-function invoke contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed functions must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "invoke_shortfall" and invokes_executed >= invokes_required:
                raise InputError(
                    f"{where} invoke_shortfall requires invokes_executed < invokes_required"
                )
            if gap_verdict == "plugin_error_spike" and not (
                invokes_executed == invokes_required
                and plugin_errors > max_plugin_errors
            ):
                raise InputError(
                    f"{where} plugin_error_spike requires full invoke coverage with "
                    "plugin_errors above max_plugin_errors"
                )
            if gap_verdict == "fallback_ceiling" and fallback_hits <= max_fallback_hits:
                raise InputError(
                    f"{where} fallback_ceiling requires fallback_hits above max_fallback_hits"
                )
        entry: dict[str, Any] = {
            "function_key": function_key.strip(),
            "invokes_required": invokes_required,
            "invokes_executed": invokes_executed,
            "plugin_errors": plugin_errors,
            "fallback_hits": fallback_hits,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        functions.append(entry)
    if passed_seen != functions_passed:
        raise InputError(
            "semantic kernel portable summary functions_passed must match passed function rows"
        )
    expected_shortfall = function_count - functions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "semantic kernel portable summary coverage_shortfall_count must equal failed functions"
        )
    should_fail = functions_passed != function_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "semantic kernel portable summary gate_verdict pass requires every plugin function invoked"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("semantic kernel portable summary gate_verdict fail requires plugin gaps")
    return {
        "run_id": run_id.strip(),
        "kernel_id": kernel_id.strip(),
        "service_profile": service_profile.strip(),
        "planner_mode": planner_mode.strip(),
        "semantic_kernel_schema": _SK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_plugin_errors": max_plugin_errors,
            "max_fallback_hits": max_fallback_hits,
            "function_count": function_count,
            "functions_passed": functions_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "function_results": functions,
    }


def relai_audit_from_semantic_kernel_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_semantic_kernel_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_errors = validated["summary"]["max_plugin_errors"]
    max_fallback = validated["summary"]["max_fallback_hits"]
    for row in validated["function_results"]:
        if row["passed"]:
            continue
        key = row["function_key"]
        findings.append({
            "id": f"semantic_kernel_{key}"[:80],
            "kind": "risk",
            "pattern": f"semantic_kernel:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable semantic_kernel.plugin_invoke_rollup/v1 from Semantic Kernel "
                "planner/plugin run distill; no live semantic-kernel traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "plugin_function_gap",
                "redacted_text": (
                    f"kernel={validated['kernel_id']}; planner={validated['planner_mode']}; "
                    f"service={validated['service_profile'][:24]}; "
                    f"invokes={row['invokes_executed']}/{row['invokes_required']}; "
                    f"errors={row['plugin_errors']}/{max_errors}; "
                    f"fallbacks={row['fallback_hits']}/{max_fallback}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.semantic-kernel-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"semantic kernel portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.semantic-kernel-discover-import",
        "benchmark_id": (
            f"semantic_kernel:{validated['kernel_id']}:{validated['planner_mode']}:"
            f"{validated['service_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Semantic Kernel per-plugin-function invoke coverage before ship; "
            "each registered function needs full invoke budget, zero plugin-error spike, "
            "and fallback ceiling — not Instructor response-field validation or DSPy module scoring."
        ),
        "findings": findings,
    }