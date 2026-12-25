"""Import portable Chroma collection segment rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CHROMA_SCHEMA = "chroma.collection_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "index_shortfall",
    "latency_overrun",
    "drift_ceiling",
    "inconclusive",
})


def load_chroma_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("chroma portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("chroma portable summary schema_version must be 1")
    report_schema = value.get("chroma_schema", _CHROMA_SCHEMA)
    if report_schema != _CHROMA_SCHEMA:
        raise InputError(
            f"chroma portable summary chroma_schema must be {_CHROMA_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    collection_id = value.get("collection_id")
    embedding_profile = value.get("embedding_profile")
    tenant_id = value.get("tenant_id")
    for label, field in (
        ("run_id", run_id),
        ("collection_id", collection_id),
        ("embedding_profile", embedding_profile),
        ("tenant_id", tenant_id),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"chroma portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("chroma portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("chroma portable summary summary.gate_verdict must be pass or fail")
    drift_ceiling = summary.get("drift_ceiling")
    if type(drift_ceiling) is not int or drift_ceiling < 0:
        raise InputError("chroma portable summary summary.drift_ceiling must be a non-negative int")
    for key in ("segment_count", "segments_passed", "index_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"chroma portable summary summary.{key} must be a non-negative int")
    segment_count = summary["segment_count"]
    segments_passed = summary["segments_passed"]
    shortfall_count = summary["index_shortfall_count"]
    raw_rows = value.get("segment_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("chroma portable summary segment_results must be a non-empty array")
    if len(raw_rows) != segment_count:
        raise InputError(
            "chroma portable summary segment_results length must match summary.segment_count"
        )
    segments: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"chroma portable summary segment_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        segment_key = row.get("segment_key")
        vectors_required = row.get("vectors_required")
        vectors_indexed = row.get("vectors_indexed")
        latency_budget = row.get("query_latency_p95_budget")
        latency_observed = row.get("query_latency_p95_observed")
        embedding_drift = row.get("embedding_drift")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(segment_key, str) or not segment_key.strip():
            raise InputError(f"{where} segment_key must be a non-empty string")
        if segment_key in seen:
            raise InputError(f"duplicate segment_key {segment_key!r}")
        seen.add(segment_key)
        if type(vectors_required) is not int or vectors_required < 1:
            raise InputError(f"{where} vectors_required must be a positive int")
        if type(vectors_indexed) is not int or vectors_indexed < 0:
            raise InputError(f"{where} vectors_indexed must be a non-negative int")
        if type(latency_budget) is not int or latency_budget < 1:
            raise InputError(f"{where} query_latency_p95_budget must be a positive int")
        if type(latency_observed) is not int or latency_observed < 0:
            raise InputError(f"{where} query_latency_p95_observed must be a non-negative int")
        if type(embedding_drift) is not int or embedding_drift < 0:
            raise InputError(f"{where} embedding_drift must be a non-negative int")
        if vectors_indexed > vectors_required:
            raise InputError(f"{where} vectors_indexed cannot exceed vectors_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            vectors_indexed == vectors_required
            and latency_observed <= latency_budget
            and embedding_drift <= drift_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match chroma segment contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed segments must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "index_shortfall" and vectors_indexed >= vectors_required:
                raise InputError(f"{where} index_shortfall requires indexed below required")
            if gap_verdict == "latency_overrun" and latency_observed <= latency_budget:
                raise InputError(f"{where} latency_overrun requires observed above budget")
            if gap_verdict == "drift_ceiling" and embedding_drift <= drift_ceiling:
                raise InputError(f"{where} drift_ceiling requires embedding_drift above ceiling")
        entry: dict[str, Any] = {
            "segment_key": segment_key.strip(),
            "vectors_required": vectors_required,
            "vectors_indexed": vectors_indexed,
            "query_latency_p95_budget": latency_budget,
            "query_latency_p95_observed": latency_observed,
            "embedding_drift": embedding_drift,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        segments.append(entry)
    if passed_seen != segments_passed:
        raise InputError(
            "chroma portable summary segments_passed must match passed segment rows"
        )
    expected_shortfall = segment_count - segments_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "chroma portable summary index_shortfall_count must equal failed segments"
        )
    should_fail = segments_passed != segment_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "chroma portable summary gate_verdict pass requires every collection segment covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("chroma portable summary gate_verdict fail requires segment gaps")
    return {
        "run_id": run_id.strip(),
        "collection_id": collection_id.strip(),
        "embedding_profile": embedding_profile.strip(),
        "tenant_id": tenant_id.strip(),
        "chroma_schema": _CHROMA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "drift_ceiling": drift_ceiling,
            "segment_count": segment_count,
            "segments_passed": segments_passed,
            "index_shortfall_count": shortfall_count,
        },
        "segment_results": segments,
    }


def relai_audit_from_chroma_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_chroma_portable_summary(report)
    findings: list[dict[str, Any]] = []
    drift_ceiling = validated["summary"]["drift_ceiling"]
    for row in validated["segment_results"]:
        if row["passed"]:
            continue
        key = row["segment_key"]
        findings.append({
            "id": f"chroma_{key}"[:80],
            "kind": "risk",
            "pattern": f"chroma:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable chroma.collection_rollup/v1 from chroma-core/Chroma embedded vector DB; "
                "no live Chroma ingest traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "chroma_segment_gap",
                "redacted_text": (
                    f"collection={validated['collection_id'][:24]}; "
                    f"profile={validated['embedding_profile'][:24]}; "
                    f"tenant={validated['tenant_id'][:16]}; "
                    f"vectors={row['vectors_indexed']}/{row['vectors_required']}; "
                    f"latency_p95={row['query_latency_p95_observed']}/{row['query_latency_p95_budget']}; "
                    f"drift={row['embedding_drift']}/{drift_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.chroma-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"chroma portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.chroma-discover-import",
        "benchmark_id": (
            f"chroma:{validated['collection_id']}:{validated['embedding_profile']}:"
            f"{validated['tenant_id']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Chroma per-collection segment index coverage before ship; "
            "each segment needs full vector index, query latency p95 within budget, and embedding drift ceiling — "
            "not Unstructured document partitions, DeepSpeed ZeRO shards, or Haystack pipeline components."
        ),
        "findings": findings,
    }