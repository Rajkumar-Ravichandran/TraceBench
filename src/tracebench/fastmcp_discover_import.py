"""Import portable FastMCP per-registered-tool exercise rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_FASTMCP_SCHEMA = "fastmcp.tool_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "invocation_shortfall",
    "schema_miss_spike",
    "server_ceiling",
    "inconclusive",
})


def load_fastmcp_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("fastmcp portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("fastmcp portable summary schema_version must be 1")
    report_schema = value.get("fastmcp_schema", _FASTMCP_SCHEMA)
    if report_schema != _FASTMCP_SCHEMA:
        raise InputError(
            f"fastmcp portable summary fastmcp_schema must be {_FASTMCP_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    server_id = value.get("server_id")
    transport_profile = value.get("transport_profile")
    auth_profile = value.get("auth_profile")
    for label, field in (
        ("run_id", run_id),
        ("server_id", server_id),
        ("transport_profile", transport_profile),
        ("auth_profile", auth_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"fastmcp portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("fastmcp portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("fastmcp portable summary summary.gate_verdict must be pass or fail")
    invocations_observed_ceiling = summary.get("invocations_observed_ceiling")
    if type(invocations_observed_ceiling) is not int or invocations_observed_ceiling < 1:
        raise InputError(
            "fastmcp portable summary summary.invocations_observed_ceiling must be a positive int"
        )
    for key in ("tool_count", "tools_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"fastmcp portable summary summary.{key} must be a non-negative int")
    tool_count = summary["tool_count"]
    tools_passed = summary["tools_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("tool_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("fastmcp portable summary tool_results must be a non-empty array")
    if len(raw_rows) != tool_count:
        raise InputError(
            "fastmcp portable summary tool_results length must match summary.tool_count"
        )
    tools: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"fastmcp portable summary tool_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        tool_name = row.get("tool_name")
        invocations_budget = row.get("invocations_budget")
        invocations_observed = row.get("invocations_observed")
        schema_fields_budget = row.get("schema_fields_budget")
        schema_fields_validated = row.get("schema_fields_validated")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise InputError(f"{where} tool_name must be a non-empty string")
        if tool_name in seen:
            raise InputError(f"duplicate tool_name {tool_name!r}")
        seen.add(tool_name)
        if type(invocations_budget) is not int or invocations_budget < 1:
            raise InputError(f"{where} invocations_budget must be a positive int")
        if type(invocations_observed) is not int or invocations_observed < 0:
            raise InputError(f"{where} invocations_observed must be a non-negative int")
        if type(schema_fields_budget) is not int or schema_fields_budget < 1:
            raise InputError(f"{where} schema_fields_budget must be a positive int")
        if type(schema_fields_validated) is not int or schema_fields_validated < 0:
            raise InputError(f"{where} schema_fields_validated must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            invocations_observed >= invocations_budget
            and schema_fields_validated >= schema_fields_budget
            and invocations_observed <= invocations_observed_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match FastMCP per-tool exercise contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tools must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "invocation_shortfall" and invocations_observed >= invocations_budget:
                raise InputError(
                    f"{where} invocation_shortfall requires invocations_observed below budget"
                )
            if gap_verdict == "schema_miss_spike" and not (
                invocations_observed >= invocations_budget
                and schema_fields_validated < schema_fields_budget
            ):
                raise InputError(
                    f"{where} schema_miss_spike requires invocation budget met with "
                    "schema_fields_validated below budget"
                )
            if gap_verdict == "server_ceiling" and not (
                invocations_observed > invocations_observed_ceiling
                and schema_fields_validated >= schema_fields_budget
                and invocations_observed >= invocations_budget
            ):
                raise InputError(
                    f"{where} server_ceiling requires invocations above ceiling with "
                    "invocation and schema budgets otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "tool_name": tool_name.strip(),
            "invocations_budget": invocations_budget,
            "invocations_observed": invocations_observed,
            "schema_fields_budget": schema_fields_budget,
            "schema_fields_validated": schema_fields_validated,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tools.append(entry)
    if passed_seen != tools_passed:
        raise InputError(
            "fastmcp portable summary tools_passed must match passed tool rows"
        )
    expected_shortfall = tool_count - tools_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "fastmcp portable summary coverage_shortfall_count must equal failed tools"
        )
    should_fail = tools_passed != tool_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "fastmcp portable summary gate_verdict pass requires every registered tool exercised"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("fastmcp portable summary gate_verdict fail requires tool exercise gaps")
    return {
        "run_id": run_id.strip(),
        "server_id": server_id.strip(),
        "transport_profile": transport_profile.strip(),
        "auth_profile": auth_profile.strip(),
        "fastmcp_schema": _FASTMCP_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "invocations_observed_ceiling": invocations_observed_ceiling,
            "tool_count": tool_count,
            "tools_passed": tools_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "tool_results": tools,
    }


def relai_audit_from_fastmcp_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_fastmcp_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["invocations_observed_ceiling"]
    for row in validated["tool_results"]:
        if row["passed"]:
            continue
        key = row["tool_name"]
        findings.append({
            "id": f"fastmcp_{key}"[:80],
            "kind": "risk",
            "pattern": f"fastmcp:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable fastmcp.tool_rollup/v1 from jlowin/fastmcp MCP server framework "
                "per-registered-tool exercise coverage; no live FastMCP server traffic in "
                "TraceBench CI."
            ),
            "excerpts": [{
                "role": "fastmcp_tool_exercise_gap",
                "redacted_text": (
                    f"server={validated['server_id']}; "
                    f"transport={validated['transport_profile'][:16]}; "
                    f"auth={validated['auth_profile'][:16]}; "
                    f"inv={row['invocations_observed']}/{row['invocations_budget']}/"
                    f"{ceiling}; "
                    f"schema={row['schema_fields_validated']}/{row['schema_fields_budget']}; "
                    f"{row['failure_summary'][:50]}"
                )[:200],
            }],
            "source": "tracebench.fastmcp-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"fastmcp portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.fastmcp-discover-import",
        "benchmark_id": (
            f"fastmcp:{validated['server_id']}:{validated['transport_profile']}:"
            f"{validated['auth_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest FastMCP per-registered-tool invocation and input-schema exercise before "
            "ship; each tool needs invocation floor, schema-field validation floor, and "
            "invocation ceiling — not browser-use action steps or Stagehand DOM nodes."
        ),
        "findings": findings,
    }