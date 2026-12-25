"""Import portable Unstructured document partition rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_UNSTRUCTURED_SCHEMA = "unstructured.partition_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "element_shortfall",
    "table_miss_spike",
    "ocr_ceiling",
    "inconclusive",
})


def load_unstructured_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("unstructured portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("unstructured portable summary schema_version must be 1")
    report_schema = value.get("unstructured_schema", _UNSTRUCTURED_SCHEMA)
    if report_schema != _UNSTRUCTURED_SCHEMA:
        raise InputError(
            f"unstructured portable summary unstructured_schema must be {_UNSTRUCTURED_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    ingest_job_id = value.get("ingest_job_id")
    source_profile = value.get("source_profile")
    doc_type = value.get("doc_type")
    for label, field in (
        ("run_id", run_id),
        ("ingest_job_id", ingest_job_id),
        ("source_profile", source_profile),
        ("doc_type", doc_type),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"unstructured portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("unstructured portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("unstructured portable summary summary.gate_verdict must be pass or fail")
    ocr_pages_ceiling = summary.get("ocr_pages_ceiling", 0)
    if type(ocr_pages_ceiling) is not int or ocr_pages_ceiling < 0:
        raise InputError(
            "unstructured portable summary summary.ocr_pages_ceiling must be a non-negative int"
        )
    for key in ("partition_count", "partitions_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"unstructured portable summary summary.{key} must be a non-negative int")
    partition_count = summary["partition_count"]
    partitions_passed = summary["partitions_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("partition_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("unstructured portable summary partition_results must be a non-empty array")
    if len(raw_rows) != partition_count:
        raise InputError(
            "unstructured portable summary partition_results length must match summary.partition_count"
        )
    partitions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"unstructured portable summary partition_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        partition_key = row.get("partition_key")
        elements_required = row.get("elements_required")
        elements_extracted = row.get("elements_extracted")
        tables_required = row.get("tables_required")
        tables_detected = row.get("tables_detected")
        ocr_pages = row.get("ocr_pages")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(partition_key, str) or not partition_key.strip():
            raise InputError(f"{where} partition_key must be a non-empty string")
        if partition_key in seen:
            raise InputError(f"duplicate partition_key {partition_key!r}")
        seen.add(partition_key)
        if type(elements_required) is not int or elements_required < 1:
            raise InputError(f"{where} elements_required must be a positive int")
        if type(elements_extracted) is not int or elements_extracted < 0:
            raise InputError(f"{where} elements_extracted must be a non-negative int")
        if type(tables_required) is not int or tables_required < 0:
            raise InputError(f"{where} tables_required must be a non-negative int")
        if type(tables_detected) is not int or tables_detected < 0:
            raise InputError(f"{where} tables_detected must be a non-negative int")
        if type(ocr_pages) is not int or ocr_pages < 0:
            raise InputError(f"{where} ocr_pages must be a non-negative int")
        if elements_extracted > elements_required:
            raise InputError(f"{where} elements_extracted cannot exceed elements_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            elements_extracted == elements_required
            and tables_detected >= tables_required
            and ocr_pages <= ocr_pages_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match unstructured partition contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed partitions must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "element_shortfall" and elements_extracted >= elements_required:
                raise InputError(f"{where} element_shortfall requires extracted < required")
            if gap_verdict == "table_miss_spike" and tables_detected >= tables_required:
                raise InputError(f"{where} table_miss_spike requires tables_detected below required")
            if gap_verdict == "ocr_ceiling" and ocr_pages <= ocr_pages_ceiling:
                raise InputError(f"{where} ocr_ceiling requires ocr_pages above ceiling")
        entry: dict[str, Any] = {
            "partition_key": partition_key.strip(),
            "elements_required": elements_required,
            "elements_extracted": elements_extracted,
            "tables_required": tables_required,
            "tables_detected": tables_detected,
            "ocr_pages": ocr_pages,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        partitions.append(entry)
    if passed_seen != partitions_passed:
        raise InputError(
            "unstructured portable summary partitions_passed must match passed partition rows"
        )
    expected_shortfall = partition_count - partitions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "unstructured portable summary coverage_shortfall_count must equal failed partitions"
        )
    should_fail = partitions_passed != partition_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "unstructured portable summary gate_verdict pass requires every document partition covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("unstructured portable summary gate_verdict fail requires partition gaps")
    return {
        "run_id": run_id.strip(),
        "ingest_job_id": ingest_job_id.strip(),
        "source_profile": source_profile.strip(),
        "doc_type": doc_type.strip(),
        "unstructured_schema": _UNSTRUCTURED_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "ocr_pages_ceiling": ocr_pages_ceiling,
            "partition_count": partition_count,
            "partitions_passed": partitions_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "partition_results": partitions,
    }


def relai_audit_from_unstructured_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_unstructured_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ocr_ceiling = validated["summary"]["ocr_pages_ceiling"]
    for row in validated["partition_results"]:
        if row["passed"]:
            continue
        key = row["partition_key"]
        findings.append({
            "id": f"unstructured_{key}"[:80],
            "kind": "risk",
            "pattern": f"unstructured:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable unstructured.partition_rollup/v1 from Unstructured-IO document ETL for LLM/RAG; "
                "no live Unstructured ingest traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "unstructured_partition_gap",
                "redacted_text": (
                    f"job={validated['ingest_job_id']}; profile={validated['source_profile'][:24]}; "
                    f"doc_type={validated['doc_type'][:16]}; "
                    f"elements={row['elements_extracted']}/{row['elements_required']}; "
                    f"tables={row['tables_detected']}/{row['tables_required']}; "
                    f"ocr_pages={row['ocr_pages']}/{ocr_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.unstructured-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"unstructured portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.unstructured-discover-import",
        "benchmark_id": (
            f"unstructured:{validated['ingest_job_id']}:{validated['source_profile']}:"
            f"{validated['doc_type']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Unstructured per-document partition coverage before ship; "
            "each partition needs full element extraction, table detection floor, and OCR page ceiling — "
            "not DeepSpeed ZeRO shards, TensorRT-LLM engine builds, or Haystack pipeline components."
        ),
        "findings": findings,
    }