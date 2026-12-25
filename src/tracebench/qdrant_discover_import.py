"""Import portable Qdrant payload index rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_QDRANT_SCHEMA = "qdrant.payload_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "filter_shortfall",
    "ef_overrun",
    "recall_ceiling",
    "inconclusive",
})


def load_qdrant_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("qdrant portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("qdrant portable summary schema_version must be 1")
    report_schema = value.get("qdrant_schema", _QDRANT_SCHEMA)
    if report_schema != _QDRANT_SCHEMA:
        raise InputError(
            f"qdrant portable summary qdrant_schema must be {_QDRANT_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    cluster_id = value.get("cluster_id")
    collection_name = value.get("collection_name")
    payload_profile = value.get("payload_profile")
    for label, field in (
        ("run_id", run_id),
        ("cluster_id", cluster_id),
        ("collection_name", collection_name),
        ("payload_profile", payload_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"qdrant portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("qdrant portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("qdrant portable summary summary.gate_verdict must be pass or fail")
    recall_ceiling = summary.get("recall_ceiling")
    if isinstance(recall_ceiling, float):
        if not recall_ceiling.is_integer() or recall_ceiling < 0:
            raise InputError("qdrant portable summary summary.recall_ceiling must be a non-negative int")
        recall_ceiling = int(recall_ceiling)
    if type(recall_ceiling) is not int or recall_ceiling < 0 or recall_ceiling > 100:
        raise InputError(
            "qdrant portable summary summary.recall_ceiling must be an int from 0 to 100"
        )
    for key in ("payload_index_count", "indexes_passed", "filter_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"qdrant portable summary summary.{key} must be a non-negative int")
    index_count = summary["payload_index_count"]
    indexes_passed = summary["indexes_passed"]
    shortfall_count = summary["filter_shortfall_count"]
    raw_rows = value.get("payload_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("qdrant portable summary payload_results must be a non-empty array")
    if len(raw_rows) != index_count:
        raise InputError(
            "qdrant portable summary payload_results length must match summary.payload_index_count"
        )
    indexes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"qdrant portable summary payload_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        payload_key = row.get("payload_key")
        filters_required = row.get("filters_required")
        filters_indexed = row.get("filters_indexed")
        ef_budget = row.get("hnsw_ef_budget")
        ef_observed = row.get("hnsw_ef_observed")
        recall_observed = row.get("recall_observed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(payload_key, str) or not payload_key.strip():
            raise InputError(f"{where} payload_key must be a non-empty string")
        if payload_key in seen:
            raise InputError(f"duplicate payload_key {payload_key!r}")
        seen.add(payload_key)
        if type(filters_required) is not int or filters_required < 1:
            raise InputError(f"{where} filters_required must be a positive int")
        if type(filters_indexed) is not int or filters_indexed < 0:
            raise InputError(f"{where} filters_indexed must be a non-negative int")
        if type(ef_budget) is not int or ef_budget < 1:
            raise InputError(f"{where} hnsw_ef_budget must be a positive int")
        if type(ef_observed) is not int or ef_observed < 0:
            raise InputError(f"{where} hnsw_ef_observed must be a non-negative int")
        if isinstance(recall_observed, float):
            if not recall_observed.is_integer():
                raise InputError(f"{where} recall_observed must be an int percent 0–100")
            recall_observed = int(recall_observed)
        if type(recall_observed) is not int or recall_observed < 0 or recall_observed > 100:
            raise InputError(f"{where} recall_observed must be an int from 0 to 100")
        if filters_indexed > filters_required:
            raise InputError(f"{where} filters_indexed cannot exceed filters_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            filters_indexed == filters_required
            and ef_observed <= ef_budget
            and recall_observed >= recall_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match qdrant payload index contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed indexes must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "filter_shortfall" and filters_indexed >= filters_required:
                raise InputError(f"{where} filter_shortfall requires indexed below required")
            if gap_verdict == "ef_overrun" and ef_observed <= ef_budget:
                raise InputError(f"{where} ef_overrun requires observed above budget")
            if gap_verdict == "recall_ceiling" and recall_observed >= recall_ceiling:
                raise InputError(f"{where} recall_ceiling requires recall_observed below ceiling")
        entry: dict[str, Any] = {
            "payload_key": payload_key.strip(),
            "filters_required": filters_required,
            "filters_indexed": filters_indexed,
            "hnsw_ef_budget": ef_budget,
            "hnsw_ef_observed": ef_observed,
            "recall_observed": recall_observed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        indexes.append(entry)
    if passed_seen != indexes_passed:
        raise InputError(
            "qdrant portable summary indexes_passed must match passed payload rows"
        )
    expected_shortfall = index_count - indexes_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "qdrant portable summary filter_shortfall_count must equal failed indexes"
        )
    should_fail = indexes_passed != index_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "qdrant portable summary gate_verdict pass requires every payload index covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("qdrant portable summary gate_verdict fail requires payload gaps")
    return {
        "run_id": run_id.strip(),
        "cluster_id": cluster_id.strip(),
        "collection_name": collection_name.strip(),
        "payload_profile": payload_profile.strip(),
        "qdrant_schema": _QDRANT_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "recall_ceiling": recall_ceiling,
            "payload_index_count": index_count,
            "indexes_passed": indexes_passed,
            "filter_shortfall_count": shortfall_count,
        },
        "payload_results": indexes,
    }


def relai_audit_from_qdrant_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_qdrant_portable_summary(report)
    findings: list[dict[str, Any]] = []
    recall_ceiling = validated["summary"]["recall_ceiling"]
    for row in validated["payload_results"]:
        if row["passed"]:
            continue
        key = row["payload_key"]
        findings.append({
            "id": f"qdrant_{key}"[:80],
            "kind": "risk",
            "pattern": f"qdrant:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable qdrant.payload_rollup/v1 from qdrant/qdrant vector search engine; "
                "no live Qdrant cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "qdrant_payload_gap",
                "redacted_text": (
                    f"cluster={validated['cluster_id'][:24]}; "
                    f"collection={validated['collection_name'][:24]}; "
                    f"profile={validated['payload_profile'][:24]}; "
                    f"filters={row['filters_indexed']}/{row['filters_required']}; "
                    f"ef={row['hnsw_ef_observed']}/{row['hnsw_ef_budget']}; "
                    f"recall={row['recall_observed']}/{recall_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.qdrant-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"qdrant portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.qdrant-discover-import",
        "benchmark_id": (
            f"qdrant:{validated['cluster_id']}:{validated['collection_name']}:"
            f"{validated['payload_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Qdrant per-payload index filter coverage before ship; "
            "each payload key needs full filter index, HNSW ef within budget, and recall at ceiling — "
            "not Chroma collection segments, Unstructured document partitions, or Haystack components."
        ),
        "findings": findings,
    }