"""Import portable Guardrails validator rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_GUARDRAILS_SCHEMA = "guardrails.validator_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "check_shortfall",
    "override_spike",
    "fail_open_ceiling",
    "inconclusive",
})


def load_guardrails_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("guardrails portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("guardrails portable summary schema_version must be 1")
    report_schema = value.get("guardrails_schema", _GUARDRAILS_SCHEMA)
    if report_schema != _GUARDRAILS_SCHEMA:
        raise InputError(
            f"guardrails portable summary guardrails_schema must be {_GUARDRAILS_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    pipeline_id = value.get("pipeline_id")
    guard_profile = value.get("guard_profile")
    model_id = value.get("model_id")
    for label, field in (
        ("run_id", run_id),
        ("pipeline_id", pipeline_id),
        ("guard_profile", guard_profile),
        ("model_id", model_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"guardrails portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("guardrails portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("guardrails portable summary summary.gate_verdict must be pass or fail")
    max_override_count = summary.get("max_override_count", 0)
    max_fail_open_hits = summary.get("max_fail_open_hits", 2)
    if type(max_override_count) is not int or max_override_count < 0:
        raise InputError(
            "guardrails portable summary summary.max_override_count must be a non-negative int"
        )
    if type(max_fail_open_hits) is not int or max_fail_open_hits < 0:
        raise InputError(
            "guardrails portable summary summary.max_fail_open_hits must be a non-negative int"
        )
    for key in ("validator_count", "validators_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"guardrails portable summary summary.{key} must be a non-negative int")
    validator_count = summary["validator_count"]
    validators_passed = summary["validators_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("validator_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("guardrails portable summary validator_results must be a non-empty array")
    if len(raw_rows) != validator_count:
        raise InputError(
            "guardrails portable summary validator_results length must match summary.validator_count"
        )
    validators: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"guardrails portable summary validator_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        validator_key = row.get("validator_key")
        checks_required = row.get("checks_required")
        checks_passed = row.get("checks_passed")
        override_count = row.get("override_count")
        fail_open_hits = row.get("fail_open_hits")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(validator_key, str) or not validator_key.strip():
            raise InputError(f"{where} validator_key must be a non-empty string")
        if validator_key in seen:
            raise InputError(f"duplicate validator_key {validator_key!r}")
        seen.add(validator_key)
        if type(checks_required) is not int or checks_required < 1:
            raise InputError(f"{where} checks_required must be a positive int")
        if type(checks_passed) is not int or checks_passed < 0:
            raise InputError(f"{where} checks_passed must be a non-negative int")
        if type(override_count) is not int or override_count < 0:
            raise InputError(f"{where} override_count must be a non-negative int")
        if type(fail_open_hits) is not int or fail_open_hits < 0:
            raise InputError(f"{where} fail_open_hits must be a non-negative int")
        if checks_passed > checks_required:
            raise InputError(f"{where} checks_passed cannot exceed checks_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            checks_passed == checks_required
            and override_count <= max_override_count
            and fail_open_hits <= max_fail_open_hits
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Guardrails validator-rail contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed validators must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "check_shortfall" and checks_passed >= checks_required:
                raise InputError(
                    f"{where} check_shortfall requires checks_passed < checks_required"
                )
            if gap_verdict == "override_spike" and not (
                checks_passed == checks_required and override_count > max_override_count
            ):
                raise InputError(
                    f"{where} override_spike requires full check coverage with "
                    "override_count above max_override_count"
                )
            if gap_verdict == "fail_open_ceiling" and fail_open_hits <= max_fail_open_hits:
                raise InputError(
                    f"{where} fail_open_ceiling requires fail_open_hits above max_fail_open_hits"
                )
        entry: dict[str, Any] = {
            "validator_key": validator_key.strip(),
            "checks_required": checks_required,
            "checks_passed": checks_passed,
            "override_count": override_count,
            "fail_open_hits": fail_open_hits,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        validators.append(entry)
    if passed_seen != validators_passed:
        raise InputError(
            "guardrails portable summary validators_passed must match passed validator rows"
        )
    expected_shortfall = validator_count - validators_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "guardrails portable summary coverage_shortfall_count must equal failed validators"
        )
    should_fail = validators_passed != validator_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "guardrails portable summary gate_verdict pass requires every validator rail exercised"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("guardrails portable summary gate_verdict fail requires validator gaps")
    return {
        "run_id": run_id.strip(),
        "pipeline_id": pipeline_id.strip(),
        "guard_profile": guard_profile.strip(),
        "model_id": model_id.strip(),
        "guardrails_schema": _GUARDRAILS_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_override_count": max_override_count,
            "max_fail_open_hits": max_fail_open_hits,
            "validator_count": validator_count,
            "validators_passed": validators_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "validator_results": validators,
    }


def relai_audit_from_guardrails_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_guardrails_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_override = validated["summary"]["max_override_count"]
    max_fail_open = validated["summary"]["max_fail_open_hits"]
    for row in validated["validator_results"]:
        if row["passed"]:
            continue
        key = row["validator_key"]
        findings.append({
            "id": f"guardrails_{key}"[:80],
            "kind": "risk",
            "pattern": f"guardrails:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable guardrails.validator_rollup/v1 from guardrails-ai/guardrails "
                "validator pipeline distill; no live Guardrails traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "validator_rail_gap",
                "redacted_text": (
                    f"pipeline={validated['pipeline_id']}; profile={validated['guard_profile']}; "
                    f"model={validated['model_id'][:24]}; "
                    f"checks={row['checks_passed']}/{row['checks_required']}; "
                    f"overrides={row['override_count']}/{max_override}; "
                    f"fail_open={row['fail_open_hits']}/{max_fail_open}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.guardrails-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"guardrails portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.guardrails-discover-import",
        "benchmark_id": (
            f"guardrails:{validated['pipeline_id']}:{validated['guard_profile']}:"
            f"{validated['model_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Guardrails per-validator rail coverage before ship; each validator needs "
            "full check budget, zero override spike, and fail-open ceiling — "
            "not Outlines generation-guide steps or Mirascope decorated-call parse failures."
        ),
        "findings": findings,
    }