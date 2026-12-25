"""Import portable Milvus partition segment flush rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MILVUS_SCHEMA = "milvus.partition_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "flush_shortfall",
    "seal_overrun",
    "consistency_ceiling",
    "inconclusive",
})


def load_milvus_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("milvus portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("milvus portable summary schema_version must be 1")
    report_schema = value.get("milvus_schema", _MILVUS_SCHEMA)
    if report_schema != _MILVUS_SCHEMA:
        raise InputError(
            f"milvus portable summary milvus_schema must be {_MILVUS_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    collection_id = value.get("collection_id")
    partition_name = value.get("partition_name")
    index_profile = value.get("index_profile")
    for label, field in (
        ("run_id", run_id),
        ("collection_id", collection_id),
        ("partition_name", partition_name),
        ("index_profile", index_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"milvus portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("milvus portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("milvus portable summary summary.gate_verdict must be pass or fail")
    consistency_ceiling = summary.get("consistency_ceiling")
    if isinstance(consistency_ceiling, float):
        if not consistency_ceiling.is_integer() or consistency_ceiling < 0:
            raise InputError(
                "milvus portable summary summary.consistency_ceiling must be a non-negative int"
            )
        consistency_ceiling = int(consistency_ceiling)
    if type(consistency_ceiling) is not int or consistency_ceiling < 0 or consistency_ceiling > 100:
        raise InputError(
            "milvus portable summary summary.consistency_ceiling must be an int from 0 to 100"
        )
    for key in ("segment_count", "segments_passed", "flush_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"milvus portable summary summary.{key} must be a non-negative int")
    segment_count = summary["segment_count"]
    segments_passed = summary["segments_passed"]
    shortfall_count = summary["flush_shortfall_count"]
    raw_rows = value.get("segment_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("milvus portable summary segment_results must be a non-empty array")
    if len(raw_rows) != segment_count:
        raise InputError(
            "milvus portable summary segment_results length must match summary.segment_count"
        )
    segments: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"milvus portable summary segment_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        segment_key = row.get("segment_key")
        entities_required = row.get("entities_required")
        entities_flushed = row.get("entities_flushed")
        seal_latency_budget = row.get("seal_latency_budget")
        seal_latency_observed = row.get("seal_latency_observed")
        consistency_observed = row.get("consistency_observed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(segment_key, str) or not segment_key.strip():
            raise InputError(f"{where} segment_key must be a non-empty string")
        if segment_key in seen:
            raise InputError(f"duplicate segment_key {segment_key!r}")
        seen.add(segment_key)
        if type(entities_required) is not int or entities_required < 1:
            raise InputError(f"{where} entities_required must be a positive int")
        if type(entities_flushed) is not int or entities_flushed < 0:
            raise InputError(f"{where} entities_flushed must be a non-negative int")
        if type(seal_latency_budget) is not int or seal_latency_budget < 1:
            raise InputError(f"{where} seal_latency_budget must be a positive int")
        if type(seal_latency_observed) is not int or seal_latency_observed < 0:
            raise InputError(f"{where} seal_latency_observed must be a non-negative int")
        if isinstance(consistency_observed, float):
            if not consistency_observed.is_integer():
                raise InputError(f"{where} consistency_observed must be an int percent 0–100")
            consistency_observed = int(consistency_observed)
        if type(consistency_observed) is not int or consistency_observed < 0 or consistency_observed > 100:
            raise InputError(f"{where} consistency_observed must be an int from 0 to 100")
        if entities_flushed > entities_required:
            raise InputError(f"{where} entities_flushed cannot exceed entities_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            entities_flushed == entities_required
            and seal_latency_observed <= seal_latency_budget
            and consistency_observed >= consistency_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match milvus partition segment contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed segments must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "flush_shortfall" and entities_flushed >= entities_required:
                raise InputError(f"{where} flush_shortfall requires flushed below required")
            if gap_verdict == "seal_overrun" and seal_latency_observed <= seal_latency_budget:
                raise InputError(f"{where} seal_overrun requires observed above budget")
            if (
                gap_verdict == "consistency_ceiling"
                and consistency_observed >= consistency_ceiling
            ):
                raise InputError(
                    f"{where} consistency_ceiling requires consistency_observed below ceiling"
                )
        entry: dict[str, Any] = {
            "segment_key": segment_key.strip(),
            "entities_required": entities_required,
            "entities_flushed": entities_flushed,
            "seal_latency_budget": seal_latency_budget,
            "seal_latency_observed": seal_latency_observed,
            "consistency_observed": consistency_observed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        segments.append(entry)
    if passed_seen != segments_passed:
        raise InputError(
            "milvus portable summary segments_passed must match passed segment rows"
        )
    expected_shortfall = segment_count - segments_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "milvus portable summary flush_shortfall_count must equal failed segments"
        )
    should_fail = segments_passed != segment_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "milvus portable summary gate_verdict pass requires every partition segment covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("milvus portable summary gate_verdict fail requires segment gaps")
    return {
        "run_id": run_id.strip(),
        "collection_id": collection_id.strip(),
        "partition_name": partition_name.strip(),
        "index_profile": index_profile.strip(),
        "milvus_schema": _MILVUS_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "consistency_ceiling": consistency_ceiling,
            "segment_count": segment_count,
            "segments_passed": segments_passed,
            "flush_shortfall_count": shortfall_count,
        },
        "segment_results": segments,
    }


def relai_audit_from_milvus_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_milvus_portable_summary(report)
    findings: list[dict[str, Any]] = []
    consistency_ceiling = validated["summary"]["consistency_ceiling"]
    for row in validated["segment_results"]:
        if row["passed"]:
            continue
        key = row["segment_key"]
        findings.append({
            "id": f"milvus_{key}"[:80],
            "kind": "risk",
            "pattern": f"milvus:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable milvus.partition_rollup/v1 from milvus-io/milvus distributed vector DB; "
                "no live Milvus cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "milvus_segment_gap",
                "redacted_text": (
                    f"collection={validated['collection_id'][:24]}; "
                    f"partition={validated['partition_name'][:24]}; "
                    f"profile={validated['index_profile'][:24]}; "
                    f"entities={row['entities_flushed']}/{row['entities_required']}; "
                    f"seal_ms={row['seal_latency_observed']}/{row['seal_latency_budget']}; "
                    f"consistency={row['consistency_observed']}/{consistency_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.milvus-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"milvus portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.milvus-discover-import",
        "benchmark_id": (
            f"milvus:{validated['collection_id']}:{validated['partition_name']}:"
            f"{validated['index_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Milvus per-partition segment flush coverage before ship; "
            "each segment needs full entity flush, seal latency within budget, and consistency at ceiling — "
            "not Weaviate class shards, LanceDB table fragments, or Qdrant payload indexes."
        ),
        "findings": findings,
    }