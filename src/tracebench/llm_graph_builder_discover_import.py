"""Import portable LLM Graph Builder per-chunk ingest rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LLM_GRAPH_BUILDER_SCHEMA = "llm_graph_builder.ingest_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "entity_link_shortfall",
    "relation_drop_spike",
    "ingest_ceiling",
    "inconclusive",
})


def load_llm_graph_builder_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("llm graph builder portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("llm graph builder portable summary schema_version must be 1")
    report_schema = value.get("llm_graph_builder_schema", _LLM_GRAPH_BUILDER_SCHEMA)
    if report_schema != _LLM_GRAPH_BUILDER_SCHEMA:
        raise InputError(
            "llm graph builder portable summary llm_graph_builder_schema must be "
            f"{_LLM_GRAPH_BUILDER_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    corpus_id = value.get("corpus_id")
    graph_profile = value.get("graph_profile")
    llm_profile = value.get("llm_profile")
    for label, field in (
        ("run_id", run_id),
        ("corpus_id", corpus_id),
        ("graph_profile", graph_profile),
        ("llm_profile", llm_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(
                f"llm graph builder portable summary {label} must be a non-empty string"
            )
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("llm graph builder portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError(
            "llm graph builder portable summary summary.gate_verdict must be pass or fail"
        )
    ingest_ceiling = summary.get("ingest_ceiling")
    if type(ingest_ceiling) is not int or ingest_ceiling < 1:
        raise InputError(
            "llm graph builder portable summary summary.ingest_ceiling must be a positive int"
        )
    for key in ("chunk_count", "chunks_passed", "materialization_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(
                f"llm graph builder portable summary summary.{key} must be a non-negative int"
            )
    chunk_count = summary["chunk_count"]
    chunks_passed = summary["chunks_passed"]
    shortfall_count = summary["materialization_shortfall_count"]
    raw_rows = value.get("chunk_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("llm graph builder portable summary chunk_results must be a non-empty array")
    if len(raw_rows) != chunk_count:
        raise InputError(
            "llm graph builder portable summary chunk_results length must match summary.chunk_count"
        )
    chunks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"llm graph builder portable summary chunk_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        chunk_id = row.get("chunk_id")
        entities_budget = row.get("entities_budget")
        entities_linked = row.get("entities_linked")
        relations_budget = row.get("relations_budget")
        relations_materialized = row.get("relations_materialized")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise InputError(f"{where} chunk_id must be a non-empty string")
        if chunk_id in seen:
            raise InputError(f"duplicate chunk_id {chunk_id!r}")
        seen.add(chunk_id)
        if type(entities_budget) is not int or entities_budget < 1:
            raise InputError(f"{where} entities_budget must be a positive int")
        if type(entities_linked) is not int or entities_linked < 0:
            raise InputError(f"{where} entities_linked must be a non-negative int")
        if type(relations_budget) is not int or relations_budget < 1:
            raise InputError(f"{where} relations_budget must be a positive int")
        if type(relations_materialized) is not int or relations_materialized < 0:
            raise InputError(f"{where} relations_materialized must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            entities_linked >= entities_budget
            and relations_materialized >= relations_budget
            and entities_linked <= ingest_ceiling
            and relations_materialized <= ingest_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match llm graph builder per-chunk materialization contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed chunks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "entity_link_shortfall" and entities_linked >= entities_budget:
                raise InputError(
                    f"{where} entity_link_shortfall requires entities_linked below budget"
                )
            if gap_verdict == "relation_drop_spike" and relations_materialized >= relations_budget:
                raise InputError(
                    f"{where} relation_drop_spike requires relations_materialized below budget"
                )
            if gap_verdict == "ingest_ceiling":
                over_ceiling = (
                    entities_linked > ingest_ceiling or relations_materialized > ingest_ceiling
                )
                if not over_ceiling:
                    raise InputError(
                        f"{where} ingest_ceiling requires entity or relation counts above ceiling"
                    )
                if entities_linked < entities_budget or relations_materialized < relations_budget:
                    raise InputError(
                        f"{where} ingest_ceiling requires budgets met before ceiling breach"
                    )
        entry: dict[str, Any] = {
            "chunk_id": chunk_id,
            "entities_budget": entities_budget,
            "entities_linked": entities_linked,
            "relations_budget": relations_budget,
            "relations_materialized": relations_materialized,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        chunks.append(entry)
    if passed_seen != chunks_passed:
        raise InputError(
            "llm graph builder portable summary chunks_passed must match passed chunk rows"
        )
    expected_shortfall = chunk_count - chunks_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "llm graph builder portable summary materialization_shortfall_count "
            "must equal failed chunks"
        )
    should_fail = chunks_passed != chunk_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "llm graph builder portable summary gate_verdict pass requires "
            "every source chunk materialized"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError(
            "llm graph builder portable summary gate_verdict fail requires materialization gaps"
        )
    return {
        "run_id": run_id.strip(),
        "corpus_id": corpus_id.strip(),
        "graph_profile": graph_profile.strip(),
        "llm_profile": llm_profile.strip(),
        "llm_graph_builder_schema": _LLM_GRAPH_BUILDER_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "ingest_ceiling": ingest_ceiling,
            "chunk_count": chunk_count,
            "chunks_passed": chunks_passed,
            "materialization_shortfall_count": shortfall_count,
        },
        "chunk_results": chunks,
    }


def relai_audit_from_llm_graph_builder_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_llm_graph_builder_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ingest_ceiling = validated["summary"]["ingest_ceiling"]
    for row in validated["chunk_results"]:
        if row["passed"]:
            continue
        key = row["chunk_id"]
        findings.append({
            "id": f"llm_gb_{key}"[:80],
            "kind": "risk",
            "pattern": f"llm_graph_builder:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable llm_graph_builder.ingest_rollup/v1 from neo4j-labs/llm-graph-builder "
                "docs→knowledge-graph runs; no live Neo4j LLM Graph Builder traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "llm_graph_builder_chunk_ingest_gap",
                "redacted_text": (
                    f"corpus={validated['corpus_id']}; graph={validated['graph_profile'][:20]}; "
                    f"llm={validated['llm_profile'][:16]}; "
                    f"entities={row['entities_linked']}/{row['entities_budget']}/{ingest_ceiling}; "
                    f"relations={row['relations_materialized']}/{row['relations_budget']}/{ingest_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.llm-graph-builder-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            "llm graph builder portable summary produced more than "
            f"{_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.llm-graph-builder-discover-import",
        "benchmark_id": (
            f"llm_graph_builder:{validated['corpus_id']}:{validated['graph_profile']}:"
            f"{validated['llm_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LLM Graph Builder per-source-chunk graph materialization before ship; "
            "each chunk needs entity-link and relation materialization floors and ingest ceilings — "
            "not Graphiti episode merges or GraphRAG community reports."
        ),
        "findings": findings,
    }