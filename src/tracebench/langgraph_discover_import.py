"""Import portable LangGraph graph-node rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LG_SCHEMA = "langgraph.graph_node_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "edge_shortfall",
    "interrupt_spike",
    "retry_ceiling",
    "inconclusive",
})


def load_langgraph_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("langgraph portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("langgraph portable summary schema_version must be 1")
    report_schema = value.get("langgraph_schema", _LG_SCHEMA)
    if report_schema != _LG_SCHEMA:
        raise InputError(f"langgraph portable summary langgraph_schema must be {_LG_SCHEMA!r}")
    run_id = value.get("run_id")
    graph_id = value.get("graph_id")
    checkpoint_policy = value.get("checkpoint_policy")
    thread_id = value.get("thread_id")
    for label, field in (
        ("run_id", run_id),
        ("graph_id", graph_id),
        ("checkpoint_policy", checkpoint_policy),
        ("thread_id", thread_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"langgraph portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("langgraph portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("langgraph portable summary summary.gate_verdict must be pass or fail")
    max_interrupts = summary.get("max_interrupts", 0)
    max_retry_loops = summary.get("max_retry_loops", 2)
    if type(max_interrupts) is not int or max_interrupts < 0:
        raise InputError("langgraph portable summary summary.max_interrupts must be a non-negative int")
    if type(max_retry_loops) is not int or max_retry_loops < 0:
        raise InputError("langgraph portable summary summary.max_retry_loops must be a non-negative int")
    for key in ("node_count", "nodes_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"langgraph portable summary summary.{key} must be a non-negative int")
    node_count = summary["node_count"]
    nodes_passed = summary["nodes_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("graph_node_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("langgraph portable summary graph_node_results must be a non-empty array")
    if len(raw_rows) != node_count:
        raise InputError(
            "langgraph portable summary graph_node_results length must match summary.node_count"
        )
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"langgraph portable summary graph_node_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        node_key = row.get("node_key")
        edges_required = row.get("edges_required")
        edges_taken = row.get("edges_taken")
        interrupts = row.get("interrupts")
        retry_loops = row.get("retry_loops")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(node_key, str) or not node_key.strip():
            raise InputError(f"{where} node_key must be a non-empty string")
        if node_key in seen:
            raise InputError(f"duplicate node_key {node_key!r}")
        seen.add(node_key)
        if type(edges_required) is not int or edges_required < 1:
            raise InputError(f"{where} edges_required must be a positive int")
        if type(edges_taken) is not int or edges_taken < 0:
            raise InputError(f"{where} edges_taken must be a non-negative int")
        if type(interrupts) is not int or interrupts < 0:
            raise InputError(f"{where} interrupts must be a non-negative int")
        if type(retry_loops) is not int or retry_loops < 0:
            raise InputError(f"{where} retry_loops must be a non-negative int")
        if edges_taken > edges_required:
            raise InputError(f"{where} edges_taken cannot exceed edges_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            edges_taken == edges_required
            and interrupts <= max_interrupts
            and retry_loops <= max_retry_loops
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match langgraph graph-node execution contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed nodes must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "edge_shortfall" and edges_taken >= edges_required:
                raise InputError(f"{where} edge_shortfall requires edges_taken < edges_required")
            if gap_verdict == "interrupt_spike" and interrupts <= max_interrupts:
                raise InputError(f"{where} interrupt_spike requires interrupts above max_interrupts")
            if gap_verdict == "retry_ceiling" and retry_loops <= max_retry_loops:
                raise InputError(
                    f"{where} retry_ceiling requires retry_loops above max_retry_loops"
                )
        entry: dict[str, Any] = {
            "node_key": node_key.strip(),
            "edges_required": edges_required,
            "edges_taken": edges_taken,
            "interrupts": interrupts,
            "retry_loops": retry_loops,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        nodes.append(entry)
    if passed_seen != nodes_passed:
        raise InputError("langgraph portable summary nodes_passed must match passed graph-node rows")
    expected_shortfall = node_count - nodes_passed
    if shortfall_count != expected_shortfall:
        raise InputError("langgraph portable summary coverage_shortfall_count must equal failed nodes")
    should_fail = nodes_passed != node_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("langgraph portable summary gate_verdict pass requires every graph node covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("langgraph portable summary gate_verdict fail requires graph-node gaps")
    return {
        "run_id": run_id.strip(),
        "graph_id": graph_id.strip(),
        "checkpoint_policy": checkpoint_policy.strip(),
        "thread_id": thread_id.strip(),
        "langgraph_schema": _LG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_interrupts": max_interrupts,
            "max_retry_loops": max_retry_loops,
            "node_count": node_count,
            "nodes_passed": nodes_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "graph_node_results": nodes,
    }


def relai_audit_from_langgraph_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_langgraph_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_interrupts = validated["summary"]["max_interrupts"]
    max_retry = validated["summary"]["max_retry_loops"]
    for row in validated["graph_node_results"]:
        if row["passed"]:
            continue
        key = row["node_key"]
        findings.append({
            "id": f"lg_{key}"[:80],
            "kind": "risk",
            "pattern": f"langgraph:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable langgraph.graph_node_rollup/v1 from LangGraph stateful run distill; "
                "no live langgraph traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "graph_node_gap",
                "redacted_text": (
                    f"graph={validated['graph_id']}; policy={validated['checkpoint_policy']}; "
                    f"thread={validated['thread_id'][:24]}; "
                    f"edges={row['edges_taken']}/{row['edges_required']}; "
                    f"interrupts={row['interrupts']}/{max_interrupts}; "
                    f"retries={row['retry_loops']}/{max_retry}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.langgraph-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"langgraph portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.langgraph-discover-import",
        "benchmark_id": (
            f"langgraph:{validated['graph_id']}:{validated['checkpoint_policy']}:"
            f"{validated['thread_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LangGraph per-graph-node execution coverage before ship; "
            "each stateful run needs full edge traversal, zero interrupt spike, and retry ceiling — "
            "not crewAI task delegation, browser navigation, or smolagents code steps."
        ),
        "findings": findings,
    }