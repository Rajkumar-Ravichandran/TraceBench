"""Import portable AutoGen agent-chat rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AUTOGEN_SCHEMA = "autogen.agent_chat_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "turn_shortfall",
    "tool_fail_spike",
    "handoff_ceiling",
    "inconclusive",
})


def load_autogen_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("autogen portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("autogen portable summary schema_version must be 1")
    report_schema = value.get("autogen_schema", _AUTOGEN_SCHEMA)
    if report_schema != _AUTOGEN_SCHEMA:
        raise InputError(f"autogen portable summary autogen_schema must be {_AUTOGEN_SCHEMA!r}")
    run_id = value.get("run_id")
    team_id = value.get("team_id")
    chat_pattern = value.get("chat_pattern")
    orchestrator = value.get("orchestrator")
    for label, field in (
        ("run_id", run_id),
        ("team_id", team_id),
        ("chat_pattern", chat_pattern),
        ("orchestrator", orchestrator),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"autogen portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("autogen portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("autogen portable summary summary.gate_verdict must be pass or fail")
    max_tool_calls_failed = summary.get("max_tool_calls_failed", 0)
    max_handoff_misses = summary.get("max_handoff_misses", 2)
    if type(max_tool_calls_failed) is not int or max_tool_calls_failed < 0:
        raise InputError(
            "autogen portable summary summary.max_tool_calls_failed must be a non-negative int"
        )
    if type(max_handoff_misses) is not int or max_handoff_misses < 0:
        raise InputError(
            "autogen portable summary summary.max_handoff_misses must be a non-negative int"
        )
    for key in ("agent_count", "agents_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"autogen portable summary summary.{key} must be a non-negative int")
    agent_count = summary["agent_count"]
    agents_passed = summary["agents_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("agent_chat_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("autogen portable summary agent_chat_results must be a non-empty array")
    if len(raw_rows) != agent_count:
        raise InputError(
            "autogen portable summary agent_chat_results length must match summary.agent_count"
        )
    agents: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"autogen portable summary agent_chat_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        agent_key = row.get("agent_key")
        turns_required = row.get("turns_required")
        turns_taken = row.get("turns_taken")
        tool_calls_failed = row.get("tool_calls_failed")
        handoff_misses = row.get("handoff_misses")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(agent_key, str) or not agent_key.strip():
            raise InputError(f"{where} agent_key must be a non-empty string")
        if agent_key in seen:
            raise InputError(f"duplicate agent_key {agent_key!r}")
        seen.add(agent_key)
        if type(turns_required) is not int or turns_required < 1:
            raise InputError(f"{where} turns_required must be a positive int")
        if type(turns_taken) is not int or turns_taken < 0:
            raise InputError(f"{where} turns_taken must be a non-negative int")
        if type(tool_calls_failed) is not int or tool_calls_failed < 0:
            raise InputError(f"{where} tool_calls_failed must be a non-negative int")
        if type(handoff_misses) is not int or handoff_misses < 0:
            raise InputError(f"{where} handoff_misses must be a non-negative int")
        if turns_taken > turns_required:
            raise InputError(f"{where} turns_taken cannot exceed turns_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            turns_taken == turns_required
            and tool_calls_failed <= max_tool_calls_failed
            and handoff_misses <= max_handoff_misses
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match autogen agent-chat turn contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed agents must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "turn_shortfall" and turns_taken >= turns_required:
                raise InputError(f"{where} turn_shortfall requires turns_taken < turns_required")
            if gap_verdict == "tool_fail_spike" and tool_calls_failed <= max_tool_calls_failed:
                raise InputError(
                    f"{where} tool_fail_spike requires tool_calls_failed above max_tool_calls_failed"
                )
            if gap_verdict == "handoff_ceiling" and handoff_misses <= max_handoff_misses:
                raise InputError(
                    f"{where} handoff_ceiling requires handoff_misses above max_handoff_misses"
                )
        entry: dict[str, Any] = {
            "agent_key": agent_key.strip(),
            "turns_required": turns_required,
            "turns_taken": turns_taken,
            "tool_calls_failed": tool_calls_failed,
            "handoff_misses": handoff_misses,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        agents.append(entry)
    if passed_seen != agents_passed:
        raise InputError("autogen portable summary agents_passed must match passed agent-chat rows")
    expected_shortfall = agent_count - agents_passed
    if shortfall_count != expected_shortfall:
        raise InputError("autogen portable summary coverage_shortfall_count must equal failed agents")
    should_fail = agents_passed != agent_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("autogen portable summary gate_verdict pass requires every agent turn covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("autogen portable summary gate_verdict fail requires agent-chat gaps")
    return {
        "run_id": run_id.strip(),
        "team_id": team_id.strip(),
        "chat_pattern": chat_pattern.strip(),
        "orchestrator": orchestrator.strip(),
        "autogen_schema": _AUTOGEN_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_tool_calls_failed": max_tool_calls_failed,
            "max_handoff_misses": max_handoff_misses,
            "agent_count": agent_count,
            "agents_passed": agents_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "agent_chat_results": agents,
    }


def relai_audit_from_autogen_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_autogen_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_tool_fail = validated["summary"]["max_tool_calls_failed"]
    max_handoff = validated["summary"]["max_handoff_misses"]
    for row in validated["agent_chat_results"]:
        if row["passed"]:
            continue
        key = row["agent_key"]
        findings.append({
            "id": f"ag_{key}"[:80],
            "kind": "risk",
            "pattern": f"autogen:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable autogen.agent_chat_rollup/v1 from AutoGen group-chat run distill; "
                "no live autogen traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "agent_chat_gap",
                "redacted_text": (
                    f"team={validated['team_id']}; pattern={validated['chat_pattern']}; "
                    f"orchestrator={validated['orchestrator'][:24]}; "
                    f"turns={row['turns_taken']}/{row['turns_required']}; "
                    f"tool_fail={row['tool_calls_failed']}/{max_tool_fail}; "
                    f"handoff={row['handoff_misses']}/{max_handoff}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.autogen-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"autogen portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.autogen-discover-import",
        "benchmark_id": (
            f"autogen:{validated['team_id']}:{validated['chat_pattern']}:"
            f"{validated['orchestrator']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest AutoGen per-agent-turn coverage before ship; "
            "each group chat needs full turn budget, zero tool-fail spike, and handoff ceiling — "
            "not LangGraph node edges, crewAI task delegation, or browser navigation."
        ),
        "findings": findings,
    }