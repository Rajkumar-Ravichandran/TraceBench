"""Import portable Weaviate class shard rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_WEAVIATE_SCHEMA = "weaviate.class_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "object_shortfall",
    "bm25_overrun",
    "hybrid_recall_ceiling",
    "inconclusive",
})


def load_weaviate_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("weaviate portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("weaviate portable summary schema_version must be 1")
    report_schema = value.get("weaviate_schema", _WEAVIATE_SCHEMA)
    if report_schema != _WEAVIATE_SCHEMA:
        raise InputError(
            f"weaviate portable summary weaviate_schema must be {_WEAVIATE_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    tenant_id = value.get("tenant_id")
    class_name = value.get("class_name")
    vectorizer_profile = value.get("vectorizer_profile")
    for label, field in (
        ("run_id", run_id),
        ("tenant_id", tenant_id),
        ("class_name", class_name),
        ("vectorizer_profile", vectorizer_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"weaviate portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("weaviate portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("weaviate portable summary summary.gate_verdict must be pass or fail")
    hybrid_recall_ceiling = summary.get("hybrid_recall_ceiling")
    if isinstance(hybrid_recall_ceiling, float):
        if not hybrid_recall_ceiling.is_integer() or hybrid_recall_ceiling < 0:
            raise InputError(
                "weaviate portable summary summary.hybrid_recall_ceiling must be a non-negative int"
            )
        hybrid_recall_ceiling = int(hybrid_recall_ceiling)
    if type(hybrid_recall_ceiling) is not int or hybrid_recall_ceiling < 0 or hybrid_recall_ceiling > 100:
        raise InputError(
            "weaviate portable summary summary.hybrid_recall_ceiling must be an int from 0 to 100"
        )
    for key in ("shard_count", "shards_passed", "object_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"weaviate portable summary summary.{key} must be a non-negative int")
    shard_count = summary["shard_count"]
    shards_passed = summary["shards_passed"]
    shortfall_count = summary["object_shortfall_count"]
    raw_rows = value.get("shard_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("weaviate portable summary shard_results must be a non-empty array")
    if len(raw_rows) != shard_count:
        raise InputError(
            "weaviate portable summary shard_results length must match summary.shard_count"
        )
    shards: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"weaviate portable summary shard_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        shard_key = row.get("shard_key")
        objects_required = row.get("objects_required")
        objects_indexed = row.get("objects_indexed")
        bm25_hits_budget = row.get("bm25_hits_budget")
        bm25_hits_observed = row.get("bm25_hits_observed")
        hybrid_recall_observed = row.get("hybrid_recall_observed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(shard_key, str) or not shard_key.strip():
            raise InputError(f"{where} shard_key must be a non-empty string")
        if shard_key in seen:
            raise InputError(f"duplicate shard_key {shard_key!r}")
        seen.add(shard_key)
        if type(objects_required) is not int or objects_required < 1:
            raise InputError(f"{where} objects_required must be a positive int")
        if type(objects_indexed) is not int or objects_indexed < 0:
            raise InputError(f"{where} objects_indexed must be a non-negative int")
        if type(bm25_hits_budget) is not int or bm25_hits_budget < 1:
            raise InputError(f"{where} bm25_hits_budget must be a positive int")
        if type(bm25_hits_observed) is not int or bm25_hits_observed < 0:
            raise InputError(f"{where} bm25_hits_observed must be a non-negative int")
        if isinstance(hybrid_recall_observed, float):
            if not hybrid_recall_observed.is_integer():
                raise InputError(f"{where} hybrid_recall_observed must be an int percent 0–100")
            hybrid_recall_observed = int(hybrid_recall_observed)
        if type(hybrid_recall_observed) is not int or hybrid_recall_observed < 0 or hybrid_recall_observed > 100:
            raise InputError(f"{where} hybrid_recall_observed must be an int from 0 to 100")
        if objects_indexed > objects_required:
            raise InputError(f"{where} objects_indexed cannot exceed objects_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            objects_indexed == objects_required
            and bm25_hits_observed <= bm25_hits_budget
            and hybrid_recall_observed >= hybrid_recall_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match weaviate class shard contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed shards must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "object_shortfall" and objects_indexed >= objects_required:
                raise InputError(f"{where} object_shortfall requires indexed below required")
            if gap_verdict == "bm25_overrun" and bm25_hits_observed <= bm25_hits_budget:
                raise InputError(f"{where} bm25_overrun requires observed above budget")
            if (
                gap_verdict == "hybrid_recall_ceiling"
                and hybrid_recall_observed >= hybrid_recall_ceiling
            ):
                raise InputError(
                    f"{where} hybrid_recall_ceiling requires hybrid_recall_observed below ceiling"
                )
        entry: dict[str, Any] = {
            "shard_key": shard_key.strip(),
            "objects_required": objects_required,
            "objects_indexed": objects_indexed,
            "bm25_hits_budget": bm25_hits_budget,
            "bm25_hits_observed": bm25_hits_observed,
            "hybrid_recall_observed": hybrid_recall_observed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        shards.append(entry)
    if passed_seen != shards_passed:
        raise InputError(
            "weaviate portable summary shards_passed must match passed shard rows"
        )
    expected_shortfall = shard_count - shards_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "weaviate portable summary object_shortfall_count must equal failed shards"
        )
    should_fail = shards_passed != shard_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "weaviate portable summary gate_verdict pass requires every class shard covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("weaviate portable summary gate_verdict fail requires shard gaps")
    return {
        "run_id": run_id.strip(),
        "tenant_id": tenant_id.strip(),
        "class_name": class_name.strip(),
        "vectorizer_profile": vectorizer_profile.strip(),
        "weaviate_schema": _WEAVIATE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "hybrid_recall_ceiling": hybrid_recall_ceiling,
            "shard_count": shard_count,
            "shards_passed": shards_passed,
            "object_shortfall_count": shortfall_count,
        },
        "shard_results": shards,
    }


def relai_audit_from_weaviate_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_weaviate_portable_summary(report)
    findings: list[dict[str, Any]] = []
    hybrid_recall_ceiling = validated["summary"]["hybrid_recall_ceiling"]
    for row in validated["shard_results"]:
        if row["passed"]:
            continue
        key = row["shard_key"]
        findings.append({
            "id": f"weaviate_{key}"[:80],
            "kind": "risk",
            "pattern": f"weaviate:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable weaviate.class_rollup/v1 from weaviate/weaviate hybrid vector + GraphQL store; "
                "no live Weaviate cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "weaviate_shard_gap",
                "redacted_text": (
                    f"tenant={validated['tenant_id'][:24]}; "
                    f"class={validated['class_name'][:24]}; "
                    f"profile={validated['vectorizer_profile'][:24]}; "
                    f"objects={row['objects_indexed']}/{row['objects_required']}; "
                    f"bm25={row['bm25_hits_observed']}/{row['bm25_hits_budget']}; "
                    f"recall={row['hybrid_recall_observed']}/{hybrid_recall_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.weaviate-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"weaviate portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.weaviate-discover-import",
        "benchmark_id": (
            f"weaviate:{validated['tenant_id']}:{validated['class_name']}:"
            f"{validated['vectorizer_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Weaviate per-class shard hybrid coverage before ship; "
            "each shard needs full object index, BM25 hits within budget, and hybrid recall at ceiling — "
            "not LanceDB table fragments, Qdrant payload indexes, or Chroma collection segments."
        ),
        "findings": findings,
    }