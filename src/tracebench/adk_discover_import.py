"""Import portable Google ADK per-session tool call rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ADK_SCHEMA = "adk.tool_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "call_shortfall",
    "args_miss_spike",
    "session_ceiling",
    "inconclusive",
})


def load_adk_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("adk portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("adk portable summary schema_version must be 1")
    report_schema = value.get("adk_schema", _ADK_SCHEMA)
    if report_schema != _ADK_SCHEMA:
        raise InputError(
            f"adk portable summary adk_schema must be {_ADK_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    session_id = value.get("session_id")
    agent_profile = value.get("agent_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("session_id", session_id),
        ("agent_profile", agent_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"adk portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("adk portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("adk portable summary summary.gate_verdict must be pass or fail")
    calls_observed_ceiling = summary.get("calls_observed_ceiling")
    if type(calls_observed_ceiling) is not int or calls_observed_ceiling < 1:
        raise InputError(
            "adk portable summary summary.calls_observed_ceiling must be a positive int"
        )
    for key in ("tool_count", "tools_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"adk portable summary summary.{key} must be a non-negative int")
    tool_count = summary["tool_count"]
    tools_passed = summary["tools_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("tool_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("adk portable summary tool_results must be a non-empty array")
    if len(raw_rows) != tool_count:
        raise InputError(
            "adk portable summary tool_results length must match summary.tool_count"
        )
    tools: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"adk portable summary tool_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        tool_name = row.get("tool_name")
        calls_budget = row.get("calls_budget")
        calls_observed = row.get("calls_observed")
        args_fields_budget = row.get("args_fields_budget")
        args_fields_validated = row.get("args_fields_validated")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise InputError(f"{where} tool_name must be a non-empty string")
        if tool_name in seen:
            raise InputError(f"duplicate tool_name {tool_name!r}")
        seen.add(tool_name)
        if type(calls_budget) is not int or calls_budget < 1:
            raise InputError(f"{where} calls_budget must be a positive int")
        if type(calls_observed) is not int or calls_observed < 0:
            raise InputError(f"{where} calls_observed must be a non-negative int")
        if type(args_fields_budget) is not int or args_fields_budget < 1:
            raise InputError(f"{where} args_fields_budget must be a positive int")
        if type(args_fields_validated) is not int or args_fields_validated < 0:
            raise InputError(f"{where} args_fields_validated must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            calls_observed >= calls_budget
            and args_fields_validated >= args_fields_budget
            and calls_observed <= calls_observed_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Google ADK per-session tool call contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tools must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "call_shortfall" and calls_observed >= calls_budget:
                raise InputError(
                    f"{where} call_shortfall requires calls_observed below budget"
                )
            if gap_verdict == "args_miss_spike" and not (
                calls_observed >= calls_budget
                and args_fields_validated < args_fields_budget
            ):
                raise InputError(
                    f"{where} args_miss_spike requires call budget met with "
                    "args_fields_validated below budget"
                )
            if gap_verdict == "session_ceiling" and not (
                calls_observed > calls_observed_ceiling
                and args_fields_validated >= args_fields_budget
                and calls_observed >= calls_budget
            ):
                raise InputError(
                    f"{where} session_ceiling requires calls above ceiling with "
                    "call and args-field budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "tool_name": tool_name.strip(),
            "calls_budget": calls_budget,
            "calls_observed": calls_observed,
            "args_fields_budget": args_fields_budget,
            "args_fields_validated": args_fields_validated,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tools.append(entry)
    if passed_seen != tools_passed:
        raise InputError(
            "adk portable summary tools_passed must match passed tool rows"
        )
    expected_shortfall = tool_count - tools_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "adk portable summary coverage_shortfall_count must equal failed tools"
        )
    should_fail = tools_passed != tool_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "adk portable summary gate_verdict pass requires every session tool exercised"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("adk portable summary gate_verdict fail requires tool exercise gaps")
    return {
        "run_id": run_id.strip(),
        "session_id": session_id.strip(),
        "agent_profile": agent_profile.strip(),
        "model_profile": model_profile.strip(),
        "adk_schema": _ADK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "calls_observed_ceiling": calls_observed_ceiling,
            "tool_count": tool_count,
            "tools_passed": tools_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "tool_results": tools,
    }


def relai_audit_from_adk_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_adk_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["calls_observed_ceiling"]
    for row in validated["tool_results"]:
        if row["passed"]:
            continue
        key = row["tool_name"]
        findings.append({
            "id": f"adk_{key}"[:80],
            "kind": "risk",
            "pattern": f"adk:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable adk.tool_rollup/v1 from google/adk-python Agent Development Kit "
                "per-session tool call coverage; no live Google ADK runtime traffic in "
                "TraceBench CI."
            ),
            "excerpts": [{
                "role": "adk_tool_call_gap",
                "redacted_text": (
                    f"session={validated['session_id']}; "
                    f"agent={validated['agent_profile'][:16]}; "
                    f"model={validated['model_profile'][:16]}; "
                    f"calls={row['calls_observed']}/{row['calls_budget']}/"
                    f"{ceiling}; "
                    f"args={row['args_fields_validated']}/{row['args_fields_budget']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.adk-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"adk portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.adk-discover-import",
        "benchmark_id": (
            f"adk:{validated['session_id']}:{validated['agent_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Google ADK per-session tool call and argument-field exercise before "
            "ship; each tool needs call floor, args-field validation floor, and "
            "session call ceiling — not A2A message kinds or FastMCP server tool lists."
        ),
        "findings": findings,
    }