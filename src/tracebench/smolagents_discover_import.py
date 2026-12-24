"""Import portable smolagents CodeAgent code-step rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SMOL_SCHEMA = "smolagents.code_step_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "interpreter_spike",
    "block_shortfall",
    "retry_ceiling",
    "inconclusive",
})


def load_smolagents_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("smolagents portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("smolagents portable summary schema_version must be 1")
    report_schema = value.get("smol_schema", _SMOL_SCHEMA)
    if report_schema != _SMOL_SCHEMA:
        raise InputError(f"smolagents portable summary smol_schema must be {_SMOL_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_id = value.get("agent_id")
    model_id = value.get("model_id")
    sandbox_profile = value.get("sandbox_profile")
    for label, field in (
        ("run_id", run_id),
        ("agent_id", agent_id),
        ("model_id", model_id),
        ("sandbox_profile", sandbox_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"smolagents portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("smolagents portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("smolagents portable summary summary.gate_verdict must be pass or fail")
    max_retry_count = summary.get("max_retry_count", 3)
    if type(max_retry_count) is not int or max_retry_count < 0:
        raise InputError("smolagents portable summary summary.max_retry_count must be a non-negative int")
    for key in ("step_count", "steps_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"smolagents portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("code_step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("smolagents portable summary code_step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError("smolagents portable summary code_step_results length must match summary.step_count")
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"smolagents portable summary code_step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        code_blocks_required = row.get("code_blocks_required")
        code_blocks_executed = row.get("code_blocks_executed")
        interpreter_errors = row.get("interpreter_errors")
        retry_count = row.get("retry_count")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(code_blocks_required) is not int or code_blocks_required < 1:
            raise InputError(f"{where} code_blocks_required must be a positive int")
        if type(code_blocks_executed) is not int or code_blocks_executed < 0:
            raise InputError(f"{where} code_blocks_executed must be a non-negative int")
        if type(interpreter_errors) is not int or interpreter_errors < 0:
            raise InputError(f"{where} interpreter_errors must be a non-negative int")
        if type(retry_count) is not int or retry_count < 0:
            raise InputError(f"{where} retry_count must be a non-negative int")
        if code_blocks_executed > code_blocks_required:
            raise InputError(f"{where} code_blocks_executed cannot exceed code_blocks_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            code_blocks_executed == code_blocks_required
            and interpreter_errors == 0
            and retry_count <= max_retry_count
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match smolagents code-step interpreter contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "block_shortfall" and code_blocks_executed >= code_blocks_required:
                raise InputError(f"{where} block_shortfall requires executed < required")
            if gap_verdict == "interpreter_spike" and interpreter_errors == 0:
                raise InputError(f"{where} interpreter_spike requires interpreter_errors > 0")
            if gap_verdict == "retry_ceiling" and retry_count <= max_retry_count:
                raise InputError(f"{where} retry_ceiling requires retry_count above max_retry_count")
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "code_blocks_required": code_blocks_required,
            "code_blocks_executed": code_blocks_executed,
            "interpreter_errors": interpreter_errors,
            "retry_count": retry_count,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError("smolagents portable summary steps_passed must match passed step rows")
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError("smolagents portable summary coverage_shortfall_count must equal failed steps")
    should_fail = steps_passed != step_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("smolagents portable summary gate_verdict pass requires every code step covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("smolagents portable summary gate_verdict fail requires code-step gaps")
    return {
        "run_id": run_id.strip(),
        "agent_id": agent_id.strip(),
        "model_id": model_id.strip(),
        "sandbox_profile": sandbox_profile.strip(),
        "smol_schema": _SMOL_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_retry_count": max_retry_count,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "code_step_results": steps,
    }


def relai_audit_from_smolagents_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_smolagents_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_retry = validated["summary"]["max_retry_count"]
    for row in validated["code_step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        findings.append({
            "id": f"smol_{key}"[:80],
            "kind": "risk",
            "pattern": f"smolagents:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable smolagents.code_step_rollup/v1 from CodeAgent run distill; "
                "no live smolagents traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "code_step_gap",
                "redacted_text": (
                    f"agent={validated['agent_id']}; model={validated['model_id']}; "
                    f"sandbox={validated['sandbox_profile']}; "
                    f"blocks={row['code_blocks_executed']}/{row['code_blocks_required']}; "
                    f"errors={row['interpreter_errors']}; "
                    f"retries={row['retry_count']}/{max_retry}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.smolagents-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"smolagents portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.smolagents-discover-import",
        "benchmark_id": (
            f"smolagents:{validated['agent_id']}:{validated['model_id']}:"
            f"{validated['sandbox_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest smolagents per-code-step interpreter coverage before ship; "
            "each CodeAgent run needs full block execution and error ceiling — "
            "not Pydantic tool validation or Agno session steps."
        ),
        "findings": findings,
    }