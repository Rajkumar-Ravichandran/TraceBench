"""Import portable LangChain LCEL runnable-step rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LC_SCHEMA = "langchain.runnable_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "step_shortfall",
    "tool_spike",
    "latency_ceiling",
    "inconclusive",
})


def load_langchain_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("langchain portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("langchain portable summary schema_version must be 1")
    report_schema = value.get("langchain_schema", _LC_SCHEMA)
    if report_schema != _LC_SCHEMA:
        raise InputError(f"langchain portable summary langchain_schema must be {_LC_SCHEMA!r}")
    run_id = value.get("run_id")
    chain_id = value.get("chain_id")
    runnable_name = value.get("runnable_name")
    runtime_profile = value.get("runtime_profile")
    for label, field in (
        ("run_id", run_id),
        ("chain_id", chain_id),
        ("runnable_name", runnable_name),
        ("runtime_profile", runtime_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"langchain portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("langchain portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("langchain portable summary summary.gate_verdict must be pass or fail")
    max_tool_invocations = summary.get("max_tool_invocations", 0)
    if type(max_tool_invocations) is not int or max_tool_invocations < 0:
        raise InputError(
            "langchain portable summary summary.max_tool_invocations must be a non-negative int"
        )
    for key in ("step_count", "steps_passed", "step_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"langchain portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["step_shortfall_count"]
    raw_rows = value.get("runnable_step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("langchain portable summary runnable_step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError(
            "langchain portable summary runnable_step_results length must match summary.step_count"
        )
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"langchain portable summary runnable_step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        steps_required = row.get("steps_required")
        steps_executed = row.get("steps_executed")
        tool_invocations = row.get("tool_invocations")
        latency_budget_ms = row.get("latency_budget_ms")
        latency_observed_ms = row.get("latency_observed_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(steps_required) is not int or steps_required < 1:
            raise InputError(f"{where} steps_required must be a positive int")
        if type(steps_executed) is not int or steps_executed < 0:
            raise InputError(f"{where} steps_executed must be a non-negative int")
        if type(tool_invocations) is not int or tool_invocations < 0:
            raise InputError(f"{where} tool_invocations must be a non-negative int")
        if type(latency_budget_ms) is not int or latency_budget_ms < 1:
            raise InputError(f"{where} latency_budget_ms must be a positive int")
        if type(latency_observed_ms) is not int or latency_observed_ms < 0:
            raise InputError(f"{where} latency_observed_ms must be a non-negative int")
        if steps_executed > steps_required:
            raise InputError(f"{where} steps_executed cannot exceed steps_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            steps_executed == steps_required
            and tool_invocations <= max_tool_invocations
            and latency_observed_ms <= latency_budget_ms
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match langchain LCEL runnable step contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "step_shortfall" and steps_executed >= steps_required:
                raise InputError(f"{where} step_shortfall requires steps_executed below steps_required")
            if gap_verdict == "tool_spike" and tool_invocations <= max_tool_invocations:
                raise InputError(f"{where} tool_spike requires tool_invocations above max_tool_invocations")
            if gap_verdict == "latency_ceiling" and latency_observed_ms <= latency_budget_ms:
                raise InputError(f"{where} latency_ceiling requires latency_observed_ms above budget")
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "steps_required": steps_required,
            "steps_executed": steps_executed,
            "tool_invocations": tool_invocations,
            "latency_budget_ms": latency_budget_ms,
            "latency_observed_ms": latency_observed_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError("langchain portable summary steps_passed must match passed runnable rows")
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "langchain portable summary step_shortfall_count must equal failed runnable steps"
        )
    should_fail = steps_passed != step_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "langchain portable summary gate_verdict pass requires every LCEL runnable step covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("langchain portable summary gate_verdict fail requires runnable step gaps")
    return {
        "run_id": run_id.strip(),
        "chain_id": chain_id.strip(),
        "runnable_name": runnable_name.strip(),
        "runtime_profile": runtime_profile.strip(),
        "langchain_schema": _LC_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_tool_invocations": max_tool_invocations,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "step_shortfall_count": shortfall_count,
        },
        "runnable_step_results": steps,
    }


def relai_audit_from_langchain_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_langchain_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_tools = validated["summary"]["max_tool_invocations"]
    for row in validated["runnable_step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        findings.append({
            "id": f"lc_{key}"[:80],
            "kind": "risk",
            "pattern": f"langchain:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable langchain.runnable_rollup/v1 from langchain-ai/langchain LCEL run distill; "
                "no live langchain invoke traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "runnable_step_gap",
                "redacted_text": (
                    f"chain={validated['chain_id'][:24]}; "
                    f"runnable={validated['runnable_name'][:24]}; "
                    f"profile={validated['runtime_profile'][:24]}; "
                    f"steps={row['steps_executed']}/{row['steps_required']}; "
                    f"tools={row['tool_invocations']}/{max_tools}; "
                    f"latency_ms={row['latency_observed_ms']}/{row['latency_budget_ms']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.langchain-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"langchain portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.langchain-discover-import",
        "benchmark_id": (
            f"langchain:{validated['chain_id']}:{validated['runnable_name']}:"
            f"{validated['runtime_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LangChain per-LCEL-runnable-step coverage before ship; "
            "each step needs full execution count, tool invocations within ceiling, and latency at budget — "
            "not mem0 memory slots, Milvus partition segments, or Weaviate class shards."
        ),
        "findings": findings,
    }