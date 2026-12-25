"""Import portable LanceDB table fragment rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LANCEDB_SCHEMA = "lancedb.table_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "compaction_shortfall",
    "index_gap",
    "staleness_ceiling",
    "inconclusive",
})


def load_lancedb_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("lancedb portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("lancedb portable summary schema_version must be 1")
    report_schema = value.get("lancedb_schema", _LANCEDB_SCHEMA)
    if report_schema != _LANCEDB_SCHEMA:
        raise InputError(
            f"lancedb portable summary lancedb_schema must be {_LANCEDB_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    dataset_id = value.get("dataset_id")
    table_name = value.get("table_name")
    storage_profile = value.get("storage_profile")
    for label, field in (
        ("run_id", run_id),
        ("dataset_id", dataset_id),
        ("table_name", table_name),
        ("storage_profile", storage_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"lancedb portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("lancedb portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("lancedb portable summary summary.gate_verdict must be pass or fail")
    staleness_ceiling = summary.get("staleness_ceiling")
    if isinstance(staleness_ceiling, float):
        if not staleness_ceiling.is_integer() or staleness_ceiling < 0:
            raise InputError("lancedb portable summary summary.staleness_ceiling must be a non-negative int")
        staleness_ceiling = int(staleness_ceiling)
    if type(staleness_ceiling) is not int or staleness_ceiling < 0:
        raise InputError("lancedb portable summary summary.staleness_ceiling must be a non-negative int")
    for key in ("fragment_count", "fragments_passed", "compaction_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"lancedb portable summary summary.{key} must be a non-negative int")
    fragment_count = summary["fragment_count"]
    fragments_passed = summary["fragments_passed"]
    shortfall_count = summary["compaction_shortfall_count"]
    raw_rows = value.get("fragment_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("lancedb portable summary fragment_results must be a non-empty array")
    if len(raw_rows) != fragment_count:
        raise InputError(
            "lancedb portable summary fragment_results length must match summary.fragment_count"
        )
    fragments: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"lancedb portable summary fragment_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        fragment_key = row.get("fragment_key")
        rows_required = row.get("rows_required")
        rows_compacted = row.get("rows_compacted")
        indices_required = row.get("indices_required")
        indices_built = row.get("indices_built")
        staleness_hours = row.get("staleness_hours")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(fragment_key, str) or not fragment_key.strip():
            raise InputError(f"{where} fragment_key must be a non-empty string")
        if fragment_key in seen:
            raise InputError(f"duplicate fragment_key {fragment_key!r}")
        seen.add(fragment_key)
        if type(rows_required) is not int or rows_required < 1:
            raise InputError(f"{where} rows_required must be a positive int")
        if type(rows_compacted) is not int or rows_compacted < 0:
            raise InputError(f"{where} rows_compacted must be a non-negative int")
        if type(indices_required) is not int or indices_required < 1:
            raise InputError(f"{where} indices_required must be a positive int")
        if type(indices_built) is not int or indices_built < 0:
            raise InputError(f"{where} indices_built must be a non-negative int")
        if isinstance(staleness_hours, float):
            if not staleness_hours.is_integer() or staleness_hours < 0:
                raise InputError(f"{where} staleness_hours must be a non-negative int")
            staleness_hours = int(staleness_hours)
        if type(staleness_hours) is not int or staleness_hours < 0:
            raise InputError(f"{where} staleness_hours must be a non-negative int")
        if rows_compacted > rows_required:
            raise InputError(f"{where} rows_compacted cannot exceed rows_required")
        if indices_built > indices_required:
            raise InputError(f"{where} indices_built cannot exceed indices_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            rows_compacted == rows_required
            and indices_built == indices_required
            and staleness_hours <= staleness_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match lancedb table fragment contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed fragments must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "compaction_shortfall" and rows_compacted >= rows_required:
                raise InputError(f"{where} compaction_shortfall requires compacted below required")
            if gap_verdict == "index_gap" and indices_built >= indices_required:
                raise InputError(f"{where} index_gap requires built below required")
            if gap_verdict == "staleness_ceiling" and staleness_hours <= staleness_ceiling:
                raise InputError(f"{where} staleness_ceiling requires staleness above ceiling")
        entry: dict[str, Any] = {
            "fragment_key": fragment_key.strip(),
            "rows_required": rows_required,
            "rows_compacted": rows_compacted,
            "indices_required": indices_required,
            "indices_built": indices_built,
            "staleness_hours": staleness_hours,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        fragments.append(entry)
    if passed_seen != fragments_passed:
        raise InputError(
            "lancedb portable summary fragments_passed must match passed fragment rows"
        )
    expected_shortfall = fragment_count - fragments_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "lancedb portable summary compaction_shortfall_count must equal failed fragments"
        )
    should_fail = fragments_passed != fragment_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "lancedb portable summary gate_verdict pass requires every table fragment covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("lancedb portable summary gate_verdict fail requires fragment gaps")
    return {
        "run_id": run_id.strip(),
        "dataset_id": dataset_id.strip(),
        "table_name": table_name.strip(),
        "storage_profile": storage_profile.strip(),
        "lancedb_schema": _LANCEDB_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "staleness_ceiling": staleness_ceiling,
            "fragment_count": fragment_count,
            "fragments_passed": fragments_passed,
            "compaction_shortfall_count": shortfall_count,
        },
        "fragment_results": fragments,
    }


def relai_audit_from_lancedb_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_lancedb_portable_summary(report)
    findings: list[dict[str, Any]] = []
    staleness_ceiling = validated["summary"]["staleness_ceiling"]
    for row in validated["fragment_results"]:
        if row["passed"]:
            continue
        key = row["fragment_key"]
        findings.append({
            "id": f"lancedb_{key}"[:80],
            "kind": "risk",
            "pattern": f"lancedb:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable lancedb.table_rollup/v1 from lancedb/lancedb columnar vector tables; "
                "no live Lance object store traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "lancedb_fragment_gap",
                "redacted_text": (
                    f"dataset={validated['dataset_id'][:24]}; "
                    f"table={validated['table_name'][:24]}; "
                    f"profile={validated['storage_profile'][:24]}; "
                    f"rows={row['rows_compacted']}/{row['rows_required']}; "
                    f"indices={row['indices_built']}/{row['indices_required']}; "
                    f"staleness={row['staleness_hours']}/{staleness_ceiling}h; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.lancedb-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"lancedb portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.lancedb-discover-import",
        "benchmark_id": (
            f"lancedb:{validated['dataset_id']}:{validated['table_name']}:"
            f"{validated['storage_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LanceDB per-table fragment compaction and index coverage before ship; "
            "each fragment needs full row compaction, vector indices built, and staleness within ceiling — "
            "not Qdrant payload filter indexes or Chroma collection segments."
        ),
        "findings": findings,
    }