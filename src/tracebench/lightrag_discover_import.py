"""Import portable LightRAG community-cluster dual-index rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LIGHTRAG_SCHEMA = "lightrag.community_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "cluster_shortfall",
    "hit_overrun",
    "graph_vector_drift_ceiling",
    "inconclusive",
})


def load_lightrag_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("lightrag portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("lightrag portable summary schema_version must be 1")
    report_schema = value.get("lightrag_schema", _LIGHTRAG_SCHEMA)
    if report_schema != _LIGHTRAG_SCHEMA:
        raise InputError(
            f"lightrag portable summary lightrag_schema must be {_LIGHTRAG_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    corpus_id = value.get("corpus_id")
    graph_profile = value.get("graph_profile")
    embed_profile = value.get("embed_profile")
    for label, field in (
        ("run_id", run_id),
        ("corpus_id", corpus_id),
        ("graph_profile", graph_profile),
        ("embed_profile", embed_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"lightrag portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("lightrag portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("lightrag portable summary summary.gate_verdict must be pass or fail")
    graph_vector_drift_ceiling = summary.get("graph_vector_drift_ceiling")
    if isinstance(graph_vector_drift_ceiling, float):
        if not graph_vector_drift_ceiling.is_integer() or graph_vector_drift_ceiling < 0:
            raise InputError(
                "lightrag portable summary summary.graph_vector_drift_ceiling "
                "must be a non-negative int"
            )
        graph_vector_drift_ceiling = int(graph_vector_drift_ceiling)
    if type(graph_vector_drift_ceiling) is not int or graph_vector_drift_ceiling < 0:
        raise InputError(
            "lightrag portable summary summary.graph_vector_drift_ceiling must be a non-negative int"
        )
    for key in ("community_count", "communities_passed", "cluster_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"lightrag portable summary summary.{key} must be a non-negative int")
    community_count = summary["community_count"]
    communities_passed = summary["communities_passed"]
    shortfall_count = summary["cluster_shortfall_count"]
    raw_rows = value.get("community_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("lightrag portable summary community_results must be a non-empty array")
    if len(raw_rows) != community_count:
        raise InputError(
            "lightrag portable summary community_results length must match summary.community_count"
        )
    communities: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"lightrag portable summary community_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        community_key = row.get("community_key")
        nodes_required = row.get("nodes_required")
        nodes_clustered = row.get("nodes_clustered")
        vector_hits_budget = row.get("vector_hits_budget")
        vector_hits_observed = row.get("vector_hits_observed")
        graph_vector_drift = row.get("graph_vector_drift")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(community_key, str) or not community_key.strip():
            raise InputError(f"{where} community_key must be a non-empty string")
        if community_key in seen:
            raise InputError(f"duplicate community_key {community_key!r}")
        seen.add(community_key)
        if type(nodes_required) is not int or nodes_required < 1:
            raise InputError(f"{where} nodes_required must be a positive int")
        if type(nodes_clustered) is not int or nodes_clustered < 0:
            raise InputError(f"{where} nodes_clustered must be a non-negative int")
        if type(vector_hits_budget) is not int or vector_hits_budget < 1:
            raise InputError(f"{where} vector_hits_budget must be a positive int")
        if type(vector_hits_observed) is not int or vector_hits_observed < 0:
            raise InputError(f"{where} vector_hits_observed must be a non-negative int")
        if isinstance(graph_vector_drift, float):
            if not graph_vector_drift.is_integer() or graph_vector_drift < 0:
                raise InputError(f"{where} graph_vector_drift must be a non-negative int")
            graph_vector_drift = int(graph_vector_drift)
        if type(graph_vector_drift) is not int or graph_vector_drift < 0:
            raise InputError(f"{where} graph_vector_drift must be a non-negative int")
        if nodes_clustered > nodes_required:
            raise InputError(f"{where} nodes_clustered cannot exceed nodes_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            nodes_clustered == nodes_required
            and vector_hits_observed <= vector_hits_budget
            and graph_vector_drift <= graph_vector_drift_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match LightRAG community dual-index contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed communities must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "cluster_shortfall" and nodes_clustered >= nodes_required:
                raise InputError(
                    f"{where} cluster_shortfall requires nodes_clustered below nodes_required"
                )
            if gap_verdict == "hit_overrun" and vector_hits_observed <= vector_hits_budget:
                raise InputError(
                    f"{where} hit_overrun requires vector_hits_observed above budget"
                )
            if (
                gap_verdict == "graph_vector_drift_ceiling"
                and graph_vector_drift <= graph_vector_drift_ceiling
            ):
                raise InputError(
                    f"{where} graph_vector_drift_ceiling requires graph_vector_drift above ceiling"
                )
        entry: dict[str, Any] = {
            "community_key": community_key.strip(),
            "nodes_required": nodes_required,
            "nodes_clustered": nodes_clustered,
            "vector_hits_budget": vector_hits_budget,
            "vector_hits_observed": vector_hits_observed,
            "graph_vector_drift": graph_vector_drift,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        communities.append(entry)
    if passed_seen != communities_passed:
        raise InputError(
            "lightrag portable summary communities_passed must match passed community rows"
        )
    expected_shortfall = community_count - communities_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "lightrag portable summary cluster_shortfall_count must equal failed community rows"
        )
    should_fail = communities_passed != community_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "lightrag portable summary gate_verdict pass requires every community cluster covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("lightrag portable summary gate_verdict fail requires cluster gaps")
    return {
        "run_id": run_id.strip(),
        "corpus_id": corpus_id.strip(),
        "graph_profile": graph_profile.strip(),
        "embed_profile": embed_profile.strip(),
        "lightrag_schema": _LIGHTRAG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "graph_vector_drift_ceiling": graph_vector_drift_ceiling,
            "community_count": community_count,
            "communities_passed": communities_passed,
            "cluster_shortfall_count": shortfall_count,
        },
        "community_results": communities,
    }


def relai_audit_from_lightrag_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_lightrag_portable_summary(report)
    findings: list[dict[str, Any]] = []
    drift_ceiling = validated["summary"]["graph_vector_drift_ceiling"]
    for row in validated["community_results"]:
        if row["passed"]:
            continue
        key = row["community_key"]
        findings.append({
            "id": f"lightrag_{key}"[:80],
            "kind": "risk",
            "pattern": f"lightrag:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable lightrag.community_rollup/v1 from HKUDS/LightRAG graph+vector "
                "dual-level RAG; no live LightRAG API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "lightrag_community_gap",
                "redacted_text": (
                    f"corpus={validated['corpus_id'][:24]}; "
                    f"graph={validated['graph_profile'][:24]}; "
                    f"embed={validated['embed_profile'][:24]}; "
                    f"nodes={row['nodes_clustered']}/{row['nodes_required']}; "
                    f"hits={row['vector_hits_observed']}/{row['vector_hits_budget']}; "
                    f"drift={row['graph_vector_drift']}/{drift_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.lightrag-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"lightrag portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.lightrag-discover-import",
        "benchmark_id": (
            f"lightrag:{validated['corpus_id']}:{validated['graph_profile']}:"
            f"{validated['embed_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LightRAG per-community cluster dual-index coverage before ship; "
            "each community needs full node clustering, vector hits within budget, and "
            "graph-vector drift at ceiling — not Graphiti episode entity shards."
        ),
        "findings": findings,
    }