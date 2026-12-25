"""Import portable BAML function rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_BAML_SCHEMA = "baml.function_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "schema_gap",
    "retry_spike",
    "parse_ceiling",
    "inconclusive",
})


def load_baml_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("baml portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("baml portable summary schema_version must be 1")
    report_schema = value.get("baml_schema", _BAML_SCHEMA)
    if report_schema != _BAML_SCHEMA:
        raise InputError(f"baml portable summary baml_schema must be {_BAML_SCHEMA!r}")
    run_id = value.get("run_id")
    baml_project = value.get("baml_project")
    client_profile = value.get("client_profile")
    for label, field in (
        ("run_id", run_id),
        ("baml_project", baml_project),
        ("client_profile", client_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"baml portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("baml portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("baml portable summary summary.gate_verdict must be pass or fail")
    max_retry_count = summary.get("max_retry_count", 2)
    max_parse_failures = summary.get("max_parse_failures", 1)
    if type(max_retry_count) is not int or max_retry_count < 0:
        raise InputError(
            "baml portable summary summary.max_retry_count must be a non-negative int"
        )
    if type(max_parse_failures) is not int or max_parse_failures < 0:
        raise InputError(
            "baml portable summary summary.max_parse_failures must be a non-negative int"
        )
    for key in ("function_count", "functions_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"baml portable summary summary.{key} must be a non-negative int")
    function_count = summary["function_count"]
    functions_passed = summary["functions_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("function_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("baml portable summary function_results must be a non-empty array")
    if len(raw_rows) != function_count:
        raise InputError(
            "baml portable summary function_results length must match summary.function_count"
        )
    functions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"baml portable summary function_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        function_key = row.get("function_key")
        schema_fields_required = row.get("schema_fields_required")
        schema_fields_present = row.get("schema_fields_present")
        retry_count = row.get("retry_count")
        parse_failures = row.get("parse_failures")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(function_key, str) or not function_key.strip():
            raise InputError(f"{where} function_key must be a non-empty string")
        if function_key in seen:
            raise InputError(f"duplicate function_key {function_key!r}")
        seen.add(function_key)
        if type(schema_fields_required) is not int or schema_fields_required < 1:
            raise InputError(f"{where} schema_fields_required must be a positive int")
        if type(schema_fields_present) is not int or schema_fields_present < 0:
            raise InputError(f"{where} schema_fields_present must be a non-negative int")
        if type(retry_count) is not int or retry_count < 0:
            raise InputError(f"{where} retry_count must be a non-negative int")
        if type(parse_failures) is not int or parse_failures < 0:
            raise InputError(f"{where} parse_failures must be a non-negative int")
        if schema_fields_present > schema_fields_required:
            raise InputError(f"{where} schema_fields_present cannot exceed schema_fields_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            schema_fields_present == schema_fields_required
            and retry_count <= max_retry_count
            and parse_failures <= max_parse_failures
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match BAML function-coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed functions must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "schema_gap" and schema_fields_present >= schema_fields_required:
                raise InputError(
                    f"{where} schema_gap requires schema_fields_present < schema_fields_required"
                )
            if gap_verdict == "retry_spike" and not (
                schema_fields_present == schema_fields_required
                and retry_count > max_retry_count
            ):
                raise InputError(
                    f"{where} retry_spike requires full schema coverage with "
                    "retry_count above max_retry_count"
                )
            if gap_verdict == "parse_ceiling" and parse_failures <= max_parse_failures:
                raise InputError(
                    f"{where} parse_ceiling requires parse_failures above max_parse_failures"
                )
        entry: dict[str, Any] = {
            "function_key": function_key.strip(),
            "schema_fields_required": schema_fields_required,
            "schema_fields_present": schema_fields_present,
            "retry_count": retry_count,
            "parse_failures": parse_failures,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        functions.append(entry)
    if passed_seen != functions_passed:
        raise InputError(
            "baml portable summary functions_passed must match passed function rows"
        )
    expected_shortfall = function_count - functions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "baml portable summary coverage_shortfall_count must equal failed functions"
        )
    should_fail = functions_passed != function_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "baml portable summary gate_verdict pass requires every BAML function exercised"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("baml portable summary gate_verdict fail requires function gaps")
    return {
        "run_id": run_id.strip(),
        "baml_project": baml_project.strip(),
        "client_profile": client_profile.strip(),
        "baml_schema": _BAML_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_retry_count": max_retry_count,
            "max_parse_failures": max_parse_failures,
            "function_count": function_count,
            "functions_passed": functions_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "function_results": functions,
    }


def relai_audit_from_baml_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_baml_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_retry = validated["summary"]["max_retry_count"]
    max_parse = validated["summary"]["max_parse_failures"]
    for row in validated["function_results"]:
        if row["passed"]:
            continue
        key = row["function_key"]
        findings.append({
            "id": f"baml_{key}"[:80],
            "kind": "risk",
            "pattern": f"baml:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable baml.function_rollup/v1 from BoundaryML/baml typed-function "
                "distill; no live BAML client traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "function_coverage_gap",
                "redacted_text": (
                    f"baml_project={validated['baml_project']}; "
                    f"function_name={key}; profile={validated['client_profile']}; "
                    f"run={validated['run_id']}; "
                    f"schema={row['schema_fields_present']}/{row['schema_fields_required']}; "
                    f"retries={row['retry_count']}/{max_retry}; "
                    f"parse_failures={row['parse_failures']}/{max_parse}; "
                    f"{row['failure_summary'][:48]}"
                )[:200],
            }],
            "source": "tracebench.baml-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"baml portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.baml-discover-import",
        "benchmark_id": (
            f"baml:{validated['baml_project']}:{validated['client_profile']}:"
            f"{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest BAML per-function typed output coverage before ship; each function needs "
            "full schema field presence, retry budget, and parse-failure ceiling — "
            "not Guardrails validator rails or Outlines guide steps."
        ),
        "findings": findings,
    }