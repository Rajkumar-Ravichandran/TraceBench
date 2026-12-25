"""Import portable Cognee ingest-node graph rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_COGNEE_SCHEMA = "cognee.ingest_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "triple_shortfall",
    "embed_overrun",
    "graph_drift_ceiling",
    "inconclusive",
})


def load_cognee_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("cognee portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("cognee portable summary schema_version must be 1")
    report_schema = value.get("cognee_schema", _COGNEE_SCHEMA)
    if report_schema != _COGNEE_SCHEMA:
        raise InputError(f"cognee portable summary cognee_schema must be {_COGNEE_SCHEMA!r}")
    run_id = value.get("run_id")
    dataset_id = value.get("dataset_id")
    ontology_profile = value.get("ontology_profile")
    pipeline_id = value.get("pipeline_id")
    for label, field in (
        ("run_id", run_id),
        ("dataset_id", dataset_id),
        ("ontology_profile", ontology_profile),
        ("pipeline_id", pipeline_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"cognee portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("cognee portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("cognee portable summary summary.gate_verdict must be pass or fail")
    graph_drift_ceiling = summary.get("graph_drift_ceiling")
    if isinstance(graph_drift_ceiling, float):
        if not graph_drift_ceiling.is_integer() or graph_drift_ceiling < 0:
            raise InputError(
                "cognee portable summary summary.graph_drift_ceiling must be a non-negative int"
            )
        graph_drift_ceiling = int(graph_drift_ceiling)
    if type(graph_drift_ceiling) is not int or graph_drift_ceiling < 0:
        raise InputError(
            "cognee portable summary summary.graph_drift_ceiling must be a non-negative int"
        )
    for key in ("node_count", "nodes_passed", "triple_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"cognee portable summary summary.{key} must be a non-negative int")
    node_count = summary["node_count"]
    nodes_passed = summary["nodes_passed"]
    shortfall_count = summary["triple_shortfall_count"]
    raw_rows = value.get("node_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("cognee portable summary node_results must be a non-empty array")
    if len(raw_rows) != node_count:
        raise InputError(
            "cognee portable summary node_results length must match summary.node_count"
        )
    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"cognee portable summary node_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        node_key = row.get("node_key")
        triples_required = row.get("triples_required")
        triples_materialized = row.get("triples_materialized")
        embed_budget = row.get("embed_budget")
        embed_used = row.get("embed_used")
        graph_drift_units = row.get("graph_drift_units")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(node_key, str) or not node_key.strip():
            raise InputError(f"{where} node_key must be a non-empty string")
        if node_key in seen:
            raise InputError(f"duplicate node_key {node_key!r}")
        seen.add(node_key)
        if type(triples_required) is not int or triples_required < 1:
            raise InputError(f"{where} triples_required must be a positive int")
        if type(triples_materialized) is not int or triples_materialized < 0:
            raise InputError(f"{where} triples_materialized must be a non-negative int")
        if type(embed_budget) is not int or embed_budget < 1:
            raise InputError(f"{where} embed_budget must be a positive int")
        if type(embed_used) is not int or embed_used < 0:
            raise InputError(f"{where} embed_used must be a non-negative int")
        if isinstance(graph_drift_units, float):
            if not graph_drift_units.is_integer() or graph_drift_units < 0:
                raise InputError(f"{where} graph_drift_units must be a non-negative int")
            graph_drift_units = int(graph_drift_units)
        if type(graph_drift_units) is not int or graph_drift_units < 0:
            raise InputError(f"{where} graph_drift_units must be a non-negative int")
        if triples_materialized > triples_required:
            raise InputError(f"{where} triples_materialized cannot exceed triples_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            triples_materialized == triples_required
            and embed_used <= embed_budget
            and graph_drift_units <= graph_drift_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Cognee ingest node graph contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed nodes must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "triple_shortfall" and triples_materialized >= triples_required:
                raise InputError(f"{where} triple_shortfall requires materialized below required")
            if gap_verdict == "embed_overrun" and embed_used <= embed_budget:
                raise InputError(f"{where} embed_overrun requires embed_used above budget")
            if gap_verdict == "graph_drift_ceiling" and graph_drift_units <= graph_drift_ceiling:
                raise InputError(f"{where} graph_drift_ceiling requires drift above ceiling")
        entry: dict[str, Any] = {
            "node_key": node_key.strip(),
            "triples_required": triples_required,
            "triples_materialized": triples_materialized,
            "embed_budget": embed_budget,
            "embed_used": embed_used,
            "graph_drift_units": graph_drift_units,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        nodes.append(entry)
    if passed_seen != nodes_passed:
        raise InputError("cognee portable summary nodes_passed must match passed node rows")
    expected_shortfall = node_count - nodes_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "cognee portable summary triple_shortfall_count must equal failed node rows"
        )
    should_fail = nodes_passed != node_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "cognee portable summary gate_verdict pass requires every ingest node covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("cognee portable summary gate_verdict fail requires ingest node gaps")
    return {
        "run_id": run_id.strip(),
        "dataset_id": dataset_id.strip(),
        "ontology_profile": ontology_profile.strip(),
        "pipeline_id": pipeline_id.strip(),
        "cognee_schema": _COGNEE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "graph_drift_ceiling": graph_drift_ceiling,
            "node_count": node_count,
            "nodes_passed": nodes_passed,
            "triple_shortfall_count": shortfall_count,
        },
        "node_results": nodes,
    }


def relai_audit_from_cognee_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_cognee_portable_summary(report)
    findings: list[dict[str, Any]] = []
    drift_ceiling = validated["summary"]["graph_drift_ceiling"]
    for row in validated["node_results"]:
        if row["passed"]:
            continue
        key = row["node_key"]
        findings.append({
            "id": f"cognee_{key}"[:80],
            "kind": "risk",
            "pattern": f"cognee:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable cognee.ingest_rollup/v1 from topoteretes/cognee knowledge graph memory; "
                "no live Cognee API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "cognee_node_gap",
                "redacted_text": (
                    f"dataset={validated['dataset_id'][:24]}; "
                    f"ontology={validated['ontology_profile'][:24]}; "
                    f"pipeline={validated['pipeline_id'][:24]}; "
                    f"triples={row['triples_materialized']}/{row['triples_required']}; "
                    f"embed={row['embed_used']}/{row['embed_budget']}; "
                    f"drift={row['graph_drift_units']}/{drift_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.cognee-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"cognee portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.cognee-discover-import",
        "benchmark_id": (
            f"cognee:{validated['dataset_id']}:{validated['ontology_profile']}:"
            f"{validated['pipeline_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Cognee per-ingest-node graph coverage before ship; "
            "each node needs full triple materialization, embedding usage within budget, and "
            "graph drift at ceiling — not Letta MemGPT core memory blocks."
        ),
        "findings": findings,
    }