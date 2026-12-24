"""Import portable Pydantic AI tool validation rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PAI_SCHEMA = "pydantic_ai.tool_validation_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "validation_shortfall",
    "retry_ceiling",
    "tool_call_missing",
    "inconclusive",
})


def load_pydantic_ai_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("pydantic ai portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("pydantic ai portable summary schema_version must be 1")
    report_schema = value.get("pai_schema", _PAI_SCHEMA)
    if report_schema != _PAI_SCHEMA:
        raise InputError(f"pydantic ai portable summary pai_schema must be {_PAI_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_name = value.get("agent_name")
    model_name = value.get("model_name")
    deps_profile = value.get("deps_profile")
    for label, field in (
        ("run_id", run_id),
        ("agent_name", agent_name),
        ("model_name", model_name),
        ("deps_profile", deps_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"pydantic ai portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("pydantic ai portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("pydantic ai portable summary summary.gate_verdict must be pass or fail")
    max_retry_count = summary.get("max_retry_count", 3)
    if type(max_retry_count) is not int or max_retry_count < 0:
        raise InputError("pydantic ai portable summary summary.max_retry_count must be a non-negative int")
    for key in ("tool_call_count", "tools_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"pydantic ai portable summary summary.{key} must be a non-negative int")
    tool_call_count = summary["tool_call_count"]
    tools_passed = summary["tools_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("tool_call_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("pydantic ai portable summary tool_call_results must be a non-empty array")
    if len(raw_rows) != tool_call_count:
        raise InputError(
            "pydantic ai portable summary tool_call_results length must match summary.tool_call_count"
        )
    tools: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"pydantic ai portable summary tool_call_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        tool_call_key = row.get("tool_call_key")
        validations_required = row.get("validations_required")
        validations_passed = row.get("validations_passed")
        schema_violations = row.get("schema_violations")
        retry_count = row.get("retry_count")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(tool_call_key, str) or not tool_call_key.strip():
            raise InputError(f"{where} tool_call_key must be a non-empty string")
        if tool_call_key in seen:
            raise InputError(f"duplicate tool_call_key {tool_call_key!r}")
        seen.add(tool_call_key)
        if type(validations_required) is not int or validations_required < 1:
            raise InputError(f"{where} validations_required must be a positive int")
        if type(validations_passed) is not int or validations_passed < 0:
            raise InputError(f"{where} validations_passed must be a non-negative int")
        if type(schema_violations) is not int or schema_violations < 0:
            raise InputError(f"{where} schema_violations must be a non-negative int")
        if type(retry_count) is not int or retry_count < 0:
            raise InputError(f"{where} retry_count must be a non-negative int")
        if validations_passed > validations_required:
            raise InputError(f"{where} validations_passed cannot exceed validations_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            validations_passed == validations_required
            and schema_violations == 0
            and retry_count <= max_retry_count
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Pydantic AI tool validation contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tool calls must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "validation_shortfall" and (
                validations_passed >= validations_required and schema_violations == 0
            ):
                raise InputError(f"{where} validation_shortfall requires validation gaps or violations")
            if gap_verdict == "retry_ceiling" and retry_count <= max_retry_count:
                raise InputError(f"{where} retry_ceiling requires retry_count above max_retry_count")
        entry: dict[str, Any] = {
            "tool_call_key": tool_call_key.strip(),
            "validations_required": validations_required,
            "validations_passed": validations_passed,
            "schema_violations": schema_violations,
            "retry_count": retry_count,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tools.append(entry)
    if passed_seen != tools_passed:
        raise InputError("pydantic ai portable summary tools_passed must match passed tool rows")
    expected_shortfall = tool_call_count - tools_passed
    if shortfall_count != expected_shortfall:
        raise InputError("pydantic ai portable summary coverage_shortfall_count must equal failed tools")
    should_fail = tools_passed != tool_call_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("pydantic ai portable summary gate_verdict pass requires every tool validated")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("pydantic ai portable summary gate_verdict fail requires tool validation gaps")
    return {
        "run_id": run_id.strip(),
        "agent_name": agent_name.strip(),
        "model_name": model_name.strip(),
        "deps_profile": deps_profile.strip(),
        "pai_schema": _PAI_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_retry_count": max_retry_count,
            "tool_call_count": tool_call_count,
            "tools_passed": tools_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "tool_call_results": tools,
    }


def relai_audit_from_pydantic_ai_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_pydantic_ai_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_retry = validated["summary"]["max_retry_count"]
    for row in validated["tool_call_results"]:
        if row["passed"]:
            continue
        key = row["tool_call_key"]
        findings.append({
            "id": f"pai_{key}"[:80],
            "kind": "risk",
            "pattern": f"pydantic_ai:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable pydantic_ai.tool_validation_rollup/v1 from Pydantic AI agent run distill; "
                "no live pydantic-ai traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "tool_validation_gap",
                "redacted_text": (
                    f"agent={validated['agent_name']}; model={validated['model_name']}; "
                    f"deps={validated['deps_profile']}; "
                    f"val={row['validations_passed']}/{row['validations_required']}; "
                    f"violations={row['schema_violations']}; "
                    f"retries={row['retry_count']}/{max_retry}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.pydantic-ai-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"pydantic ai portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.pydantic-ai-discover-import",
        "benchmark_id": (
            f"pydantic_ai:{validated['agent_name']}:{validated['model_name']}:"
            f"{validated['deps_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Pydantic AI per-tool-call schema validation before ship; "
            "each agent run needs full validation coverage and retry ceiling — not Agno session steps."
        ),
        "findings": findings,
    }