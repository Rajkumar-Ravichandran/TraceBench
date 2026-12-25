"""Import portable ScrapeGraphAI graph-node rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SG_SCHEMA = "scrapegraph.node_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "node_shortfall",
    "field_overrun",
    "hallucination_ceiling",
    "inconclusive",
})


def load_scrapegraph_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("scrapegraph portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("scrapegraph portable summary schema_version must be 1")
    report_schema = value.get("scrapegraph_schema", _SG_SCHEMA)
    if report_schema != _SG_SCHEMA:
        raise InputError(
            f"scrapegraph portable summary scrapegraph_schema must be {_SG_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    graph_id = value.get("graph_id")
    target_profile = value.get("target_profile")
    llm_profile = value.get("llm_profile")
    for label, field in (
        ("run_id", run_id),
        ("graph_id", graph_id),
        ("target_profile", target_profile),
        ("llm_profile", llm_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"scrapegraph portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("scrapegraph portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("scrapegraph portable summary summary.gate_verdict must be pass or fail")
    hallucination_ceiling = summary.get("hallucination_ceiling")
    if type(hallucination_ceiling) not in (int, float) or hallucination_ceiling < 0:
        raise InputError(
            "scrapegraph portable summary summary.hallucination_ceiling must be a non-negative number"
        )
    hallucination_ceiling = float(hallucination_ceiling)
    for key in ("node_count", "nodes_passed", "node_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"scrapegraph portable summary summary.{key} must be a non-negative int")
    node_count = summary["node_count"]
    nodes_passed = summary["nodes_passed"]
    shortfall_count = summary["node_shortfall_count"]
    raw_rows = value.get("node_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("scrapegraph portable summary node_results must be a non-empty array")
    if len(raw_rows) != node_count:
        raise InputError(
            "scrapegraph portable summary node_results length must match summary.node_count"
        )
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"scrapegraph portable summary node_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        node_key = row.get("node_key")
        nodes_required = row.get("nodes_required")
        nodes_executed = row.get("nodes_executed")
        fields_budget = row.get("fields_budget")
        fields_extracted = row.get("fields_extracted")
        hallucination_score = row.get("hallucination_score")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(node_key, str) or not node_key.strip():
            raise InputError(f"{where} node_key must be a non-empty string")
        if node_key in seen:
            raise InputError(f"duplicate node_key {node_key!r}")
        seen.add(node_key)
        if type(nodes_required) is not int or nodes_required < 1:
            raise InputError(f"{where} nodes_required must be a positive int")
        if type(nodes_executed) is not int or nodes_executed < 0:
            raise InputError(f"{where} nodes_executed must be a non-negative int")
        if type(fields_budget) is not int or fields_budget < 1:
            raise InputError(f"{where} fields_budget must be a positive int")
        if type(fields_extracted) is not int or fields_extracted < 0:
            raise InputError(f"{where} fields_extracted must be a non-negative int")
        if type(hallucination_score) not in (int, float) or hallucination_score < 0:
            raise InputError(f"{where} hallucination_score must be a non-negative number")
        hallucination_score = float(hallucination_score)
        if nodes_executed > nodes_required:
            raise InputError(f"{where} nodes_executed cannot exceed nodes_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            nodes_executed == nodes_required
            and fields_extracted <= fields_budget
            and hallucination_score <= hallucination_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match ScrapeGraph graph-node scrape contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed nodes must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "node_shortfall" and nodes_executed >= nodes_required:
                raise InputError(
                    f"{where} node_shortfall requires nodes_executed below nodes_required"
                )
            if gap_verdict == "field_overrun" and fields_extracted <= fields_budget:
                raise InputError(f"{where} field_overrun requires fields_extracted above fields_budget")
            if gap_verdict == "hallucination_ceiling" and hallucination_score <= hallucination_ceiling:
                raise InputError(
                    f"{where} hallucination_ceiling requires hallucination_score above ceiling"
                )
        entry: dict[str, Any] = {
            "node_key": node_key.strip(),
            "nodes_required": nodes_required,
            "nodes_executed": nodes_executed,
            "fields_budget": fields_budget,
            "fields_extracted": fields_extracted,
            "hallucination_score": hallucination_score,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        nodes.append(entry)
    if passed_seen != nodes_passed:
        raise InputError("scrapegraph portable summary nodes_passed must match passed node rows")
    expected_shortfall = node_count - nodes_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "scrapegraph portable summary node_shortfall_count must equal failed nodes"
        )
    should_fail = nodes_passed != node_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "scrapegraph portable summary gate_verdict pass requires every graph node covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("scrapegraph portable summary gate_verdict fail requires node gaps")
    return {
        "run_id": run_id.strip(),
        "graph_id": graph_id.strip(),
        "target_profile": target_profile.strip(),
        "llm_profile": llm_profile.strip(),
        "scrapegraph_schema": _SG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "hallucination_ceiling": hallucination_ceiling,
            "node_count": node_count,
            "nodes_passed": nodes_passed,
            "node_shortfall_count": shortfall_count,
        },
        "node_results": nodes,
    }


def relai_audit_from_scrapegraph_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_scrapegraph_portable_summary(report)
    findings: list[dict[str, Any]] = []
    hallucination_ceiling = validated["summary"]["hallucination_ceiling"]
    for row in validated["node_results"]:
        if row["passed"]:
            continue
        key = row["node_key"]
        findings.append({
            "id": f"scrapegraph_{key}"[:80],
            "kind": "risk",
            "pattern": f"scrapegraph:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable scrapegraph.node_rollup/v1 from ScrapeGraphAI LLM-guided scrape graphs; "
                "no live ScrapeGraph API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "scrapegraph_node_gap",
                "redacted_text": (
                    f"graph={validated['graph_id'][:24]}; "
                    f"target={validated['target_profile'][:24]}; "
                    f"llm={validated['llm_profile'][:24]}; "
                    f"nodes={row['nodes_executed']}/{row['nodes_required']}; "
                    f"fields={row['fields_extracted']}/{row['fields_budget']}; "
                    f"halluc={row['hallucination_score']:.3f}/{hallucination_ceiling:.3f}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.scrapegraph-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"scrapegraph portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.scrapegraph-discover-import",
        "benchmark_id": (
            f"scrapegraph:{validated['graph_id']}:{validated['target_profile']}:"
            f"{validated['llm_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest ScrapeGraph per-graph-node scrape coverage before ship; "
            "each node needs full execution budget, extracted fields within budget, and "
            "hallucination score at ceiling — not Jina Reader fetch-chunk rows."
        ),
        "findings": findings,
    }