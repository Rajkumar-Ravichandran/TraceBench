"""Import portable Graphiti episode entity-merge rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_GRAPHITI_SCHEMA = "graphiti.episode_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "entity_shortfall",
    "edge_churn_spike",
    "temporal_conflict_ceiling",
    "inconclusive",
})


def load_graphiti_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("graphiti portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("graphiti portable summary schema_version must be 1")
    report_schema = value.get("graphiti_schema", _GRAPHITI_SCHEMA)
    if report_schema != _GRAPHITI_SCHEMA:
        raise InputError(
            f"graphiti portable summary graphiti_schema must be {_GRAPHITI_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    graph_id = value.get("graph_id")
    tenant_profile = value.get("tenant_profile")
    ontology_id = value.get("ontology_id")
    for label, field in (
        ("run_id", run_id),
        ("graph_id", graph_id),
        ("tenant_profile", tenant_profile),
        ("ontology_id", ontology_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"graphiti portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("graphiti portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("graphiti portable summary summary.gate_verdict must be pass or fail")
    temporal_conflict_ceiling = summary.get("temporal_conflict_ceiling")
    if isinstance(temporal_conflict_ceiling, float):
        if not temporal_conflict_ceiling.is_integer() or temporal_conflict_ceiling < 0:
            raise InputError(
                "graphiti portable summary summary.temporal_conflict_ceiling "
                "must be a non-negative int"
            )
        temporal_conflict_ceiling = int(temporal_conflict_ceiling)
    if type(temporal_conflict_ceiling) is not int or temporal_conflict_ceiling < 0:
        raise InputError(
            "graphiti portable summary summary.temporal_conflict_ceiling must be a non-negative int"
        )
    for key in ("episode_count", "episodes_passed", "entity_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"graphiti portable summary summary.{key} must be a non-negative int")
    episode_count = summary["episode_count"]
    episodes_passed = summary["episodes_passed"]
    shortfall_count = summary["entity_shortfall_count"]
    raw_rows = value.get("episode_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("graphiti portable summary episode_results must be a non-empty array")
    if len(raw_rows) != episode_count:
        raise InputError(
            "graphiti portable summary episode_results length must match summary.episode_count"
        )
    episodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"graphiti portable summary episode_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        episode_key = row.get("episode_key")
        entities_required = row.get("entities_required")
        entities_merged = row.get("entities_merged")
        edges_pruned = row.get("edges_pruned")
        edges_added = row.get("edges_added")
        edge_churn_budget = row.get("edge_churn_budget")
        temporal_conflicts = row.get("temporal_conflicts")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(episode_key, str) or not episode_key.strip():
            raise InputError(f"{where} episode_key must be a non-empty string")
        if episode_key in seen:
            raise InputError(f"duplicate episode_key {episode_key!r}")
        seen.add(episode_key)
        if type(entities_required) is not int or entities_required < 1:
            raise InputError(f"{where} entities_required must be a positive int")
        if type(entities_merged) is not int or entities_merged < 0:
            raise InputError(f"{where} entities_merged must be a non-negative int")
        if type(edges_pruned) is not int or edges_pruned < 0:
            raise InputError(f"{where} edges_pruned must be a non-negative int")
        if type(edges_added) is not int or edges_added < 0:
            raise InputError(f"{where} edges_added must be a non-negative int")
        if type(edge_churn_budget) is not int or edge_churn_budget < 1:
            raise InputError(f"{where} edge_churn_budget must be a positive int")
        if isinstance(temporal_conflicts, float):
            if not temporal_conflicts.is_integer() or temporal_conflicts < 0:
                raise InputError(f"{where} temporal_conflicts must be a non-negative int")
            temporal_conflicts = int(temporal_conflicts)
        if type(temporal_conflicts) is not int or temporal_conflicts < 0:
            raise InputError(f"{where} temporal_conflicts must be a non-negative int")
        if entities_merged > entities_required:
            raise InputError(f"{where} entities_merged cannot exceed entities_required")
        edge_churn = edges_pruned + edges_added
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            entities_merged == entities_required
            and edge_churn <= edge_churn_budget
            and temporal_conflicts <= temporal_conflict_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Graphiti episode entity merge contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed episodes must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "entity_shortfall" and entities_merged >= entities_required:
                raise InputError(
                    f"{where} entity_shortfall requires entities_merged below entities_required"
                )
            if gap_verdict == "edge_churn_spike" and edge_churn <= edge_churn_budget:
                raise InputError(
                    f"{where} edge_churn_spike requires edges_pruned+edges_added above budget"
                )
            if (
                gap_verdict == "temporal_conflict_ceiling"
                and temporal_conflicts <= temporal_conflict_ceiling
            ):
                raise InputError(
                    f"{where} temporal_conflict_ceiling requires temporal_conflicts above ceiling"
                )
        entry: dict[str, Any] = {
            "episode_key": episode_key.strip(),
            "entities_required": entities_required,
            "entities_merged": entities_merged,
            "edges_pruned": edges_pruned,
            "edges_added": edges_added,
            "edge_churn_budget": edge_churn_budget,
            "temporal_conflicts": temporal_conflicts,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        episodes.append(entry)
    if passed_seen != episodes_passed:
        raise InputError("graphiti portable summary episodes_passed must match passed episode rows")
    expected_shortfall = episode_count - episodes_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "graphiti portable summary entity_shortfall_count must equal failed episode rows"
        )
    should_fail = episodes_passed != episode_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "graphiti portable summary gate_verdict pass requires every episode entity merge covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("graphiti portable summary gate_verdict fail requires episode merge gaps")
    return {
        "run_id": run_id.strip(),
        "graph_id": graph_id.strip(),
        "tenant_profile": tenant_profile.strip(),
        "ontology_id": ontology_id.strip(),
        "graphiti_schema": _GRAPHITI_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "temporal_conflict_ceiling": temporal_conflict_ceiling,
            "episode_count": episode_count,
            "episodes_passed": episodes_passed,
            "entity_shortfall_count": shortfall_count,
        },
        "episode_results": episodes,
    }


def relai_audit_from_graphiti_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_graphiti_portable_summary(report)
    findings: list[dict[str, Any]] = []
    temporal_conflict_ceiling = validated["summary"]["temporal_conflict_ceiling"]
    for row in validated["episode_results"]:
        if row["passed"]:
            continue
        key = row["episode_key"]
        churn = row["edges_pruned"] + row["edges_added"]
        findings.append({
            "id": f"graphiti_{key}"[:80],
            "kind": "risk",
            "pattern": f"graphiti:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable graphiti.episode_rollup/v1 from getzep/graphiti temporal knowledge "
                "graph for agents; no live Graphiti API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "graphiti_episode_gap",
                "redacted_text": (
                    f"graph={validated['graph_id'][:24]}; "
                    f"tenant={validated['tenant_profile'][:24]}; "
                    f"ontology={validated['ontology_id'][:24]}; "
                    f"entities={row['entities_merged']}/{row['entities_required']}; "
                    f"churn={churn}/{row['edge_churn_budget']}; "
                    f"conflicts={row['temporal_conflicts']}/{temporal_conflict_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.graphiti-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"graphiti portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.graphiti-discover-import",
        "benchmark_id": (
            f"graphiti:{validated['graph_id']}:{validated['tenant_profile']}:"
            f"{validated['ontology_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Graphiti per-episode entity merge coverage before ship; "
            "each episode needs full entity merge, edge churn within budget, and temporal "
            "conflicts at ceiling — not Zep session_rollup fact shards."
        ),
        "findings": findings,
    }