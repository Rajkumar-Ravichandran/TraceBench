"""Import portable Instructor response-field validation rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_INSTRUCTOR_SCHEMA = "instructor.response_validation_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "validation_shortfall",
    "repair_ceiling",
    "schema_drift",
    "inconclusive",
})


def load_instructor_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("instructor portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("instructor portable summary schema_version must be 1")
    report_schema = value.get("instructor_schema", _INSTRUCTOR_SCHEMA)
    if report_schema != _INSTRUCTOR_SCHEMA:
        raise InputError(
            f"instructor portable summary instructor_schema must be {_INSTRUCTOR_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    model_id = value.get("model_id")
    response_model = value.get("response_model")
    schema_hash = value.get("schema_hash")
    for label, field in (
        ("run_id", run_id),
        ("model_id", model_id),
        ("response_model", response_model),
        ("schema_hash", schema_hash),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"instructor portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("instructor portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("instructor portable summary summary.gate_verdict must be pass or fail")
    max_validation_errors = summary.get("max_validation_errors", 0)
    max_repair_attempts = summary.get("max_repair_attempts", 3)
    if type(max_validation_errors) is not int or max_validation_errors < 0:
        raise InputError(
            "instructor portable summary summary.max_validation_errors must be a non-negative int"
        )
    if type(max_repair_attempts) is not int or max_repair_attempts < 0:
        raise InputError(
            "instructor portable summary summary.max_repair_attempts must be a non-negative int"
        )
    for key in ("field_count", "fields_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"instructor portable summary summary.{key} must be a non-negative int")
    field_count = summary["field_count"]
    fields_passed = summary["fields_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("field_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("instructor portable summary field_results must be a non-empty array")
    if len(raw_rows) != field_count:
        raise InputError(
            "instructor portable summary field_results length must match summary.field_count"
        )
    fields: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"instructor portable summary field_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        field_key = row.get("field_key")
        fields_required = row.get("fields_required")
        fields_validated = row.get("fields_validated")
        validation_errors = row.get("validation_errors")
        repair_attempts = row.get("repair_attempts")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(field_key, str) or not field_key.strip():
            raise InputError(f"{where} field_key must be a non-empty string")
        if field_key in seen:
            raise InputError(f"duplicate field_key {field_key!r}")
        seen.add(field_key)
        if type(fields_required) is not int or fields_required < 1:
            raise InputError(f"{where} fields_required must be a positive int")
        if type(fields_validated) is not int or fields_validated < 0:
            raise InputError(f"{where} fields_validated must be a non-negative int")
        if type(validation_errors) is not int or validation_errors < 0:
            raise InputError(f"{where} validation_errors must be a non-negative int")
        if type(repair_attempts) is not int or repair_attempts < 0:
            raise InputError(f"{where} repair_attempts must be a non-negative int")
        if fields_validated > fields_required:
            raise InputError(f"{where} fields_validated cannot exceed fields_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            fields_validated == fields_required
            and validation_errors <= max_validation_errors
            and repair_attempts <= max_repair_attempts
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Instructor response-field validation contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed fields must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "validation_shortfall" and fields_validated >= fields_required:
                raise InputError(
                    f"{where} validation_shortfall requires fields_validated < fields_required"
                )
            if gap_verdict == "schema_drift" and not (
                fields_validated == fields_required
                and validation_errors > max_validation_errors
            ):
                raise InputError(
                    f"{where} schema_drift requires full field coverage with validation_errors "
                    "above max_validation_errors"
                )
            if gap_verdict == "repair_ceiling" and repair_attempts <= max_repair_attempts:
                raise InputError(
                    f"{where} repair_ceiling requires repair_attempts above max_repair_attempts"
                )
        entry: dict[str, Any] = {
            "field_key": field_key.strip(),
            "fields_required": fields_required,
            "fields_validated": fields_validated,
            "validation_errors": validation_errors,
            "repair_attempts": repair_attempts,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        fields.append(entry)
    if passed_seen != fields_passed:
        raise InputError("instructor portable summary fields_passed must match passed field rows")
    expected_shortfall = field_count - fields_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "instructor portable summary coverage_shortfall_count must equal failed fields"
        )
    should_fail = fields_passed != field_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "instructor portable summary gate_verdict pass requires every response field validated"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("instructor portable summary gate_verdict fail requires field gaps")
    return {
        "run_id": run_id.strip(),
        "model_id": model_id.strip(),
        "response_model": response_model.strip(),
        "schema_hash": schema_hash.strip(),
        "instructor_schema": _INSTRUCTOR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_validation_errors": max_validation_errors,
            "max_repair_attempts": max_repair_attempts,
            "field_count": field_count,
            "fields_passed": fields_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "field_results": fields,
    }


def relai_audit_from_instructor_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_instructor_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_errors = validated["summary"]["max_validation_errors"]
    max_repairs = validated["summary"]["max_repair_attempts"]
    for row in validated["field_results"]:
        if row["passed"]:
            continue
        key = row["field_key"]
        findings.append({
            "id": f"instructor_{key}"[:80],
            "kind": "risk",
            "pattern": f"instructor:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable instructor.response_validation_rollup/v1 from Instructor "
                "structured-output run distill; no live instructor traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "response_field_gap",
                "redacted_text": (
                    f"model={validated['model_id']}; response_model={validated['response_model']}; "
                    f"schema={validated['schema_hash'][:16]}; "
                    f"fields={row['fields_validated']}/{row['fields_required']}; "
                    f"errors={row['validation_errors']}/{max_errors}; "
                    f"repairs={row['repair_attempts']}/{max_repairs}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.instructor-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"instructor portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.instructor-discover-import",
        "benchmark_id": (
            f"instructor:{validated['response_model']}:{validated['model_id']}:"
            f"{validated['schema_hash']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Instructor per-response-field Pydantic validation before ship; "
            "each structured output needs full field coverage, zero schema drift, and repair ceiling — "
            "not DSPy program-module scoring or Pydantic AI tool-call rows."
        ),
        "findings": findings,
    }