"""Import portable LangExtract run summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_langextract_portable_run_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("langextract portable run summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("langextract portable run summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("langextract portable run summary run_id must be a non-empty string")
    task_id = value.get("task_id")
    if not isinstance(task_id, str) or not task_id.strip():
        raise InputError("langextract portable run summary task_id must be a non-empty string")
    model = value.get("model")
    if not isinstance(model, str) or not model.strip():
        raise InputError("langextract portable run summary model must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("langextract portable run summary summary must be an object")
    for key in ("total_chunks", "failed_chunks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"langextract portable run summary summary.{key} must be a non-negative int")
    successful_chunks = summary.get("successful_chunks")
    if successful_chunks is not None:
        if type(successful_chunks) is not int or successful_chunks < 0:
            raise InputError(
                "langextract portable run summary summary.successful_chunks must be a non-negative int when provided"
            )
        if successful_chunks + summary["failed_chunks"] != summary["total_chunks"]:
            raise InputError("langextract portable run summary chunk counts must sum to total_chunks")
    chunk_results = value.get("chunk_results")
    if not isinstance(chunk_results, list) or not chunk_results:
        raise InputError("langextract portable run summary chunk_results must be a non-empty array")
    if len(chunk_results) != summary["total_chunks"]:
        raise InputError(
            "langextract portable run summary chunk_results length must match summary.total_chunks"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(chunk_results, start=1):
        where = f"langextract portable run summary chunk {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        chunk_id = row.get("chunk_id")
        alignment_ok = row.get("alignment_ok")
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise InputError(f"{where} chunk_id must be a non-empty string")
        if chunk_id in seen:
            raise InputError(f"duplicate chunk_id {chunk_id!r}")
        seen.add(chunk_id)
        if type(alignment_ok) is not bool:
            raise InputError(f"{where} alignment_ok must be a boolean")
        extraction_count = row.get("extraction_count", 0)
        if type(extraction_count) is not int or extraction_count < 0:
            raise InputError(f"{where} extraction_count must be a non-negative int when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "chunk_id": chunk_id,
            "alignment_ok": alignment_ok,
            "extraction_count": extraction_count,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "task_id": task_id,
        "model": model,
        "summary": summary,
        "chunk_results": normalized,
    }


def relai_audit_from_langextract_run_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_langextract_portable_run_summary(report)
    failures = [row for row in validated["chunk_results"] if not row["alignment_ok"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        chunk_id = row["chunk_id"]
        detail = row.get("failure_reason") or "chunk alignment or grounding check failed"
        count = row["extraction_count"]
        findings.append({
            "id": chunk_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"langextract-chunk:{validated['task_id']}",
            "confidence": "high",
            "mechanism": (
                "Portable LangExtract rollup import (offline); no lx.extract / API in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"chunk={chunk_id}; model={validated['model']}; extractions={count}; {detail[:96]}"
                ),
            }],
            "source": "tracebench.langextract-discover-import",
        })
    failed = validated["summary"]["failed_chunks"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.langextract-discover-import",
        "benchmark_id": f"{validated['task_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair grounding QA with ds-decision evidence receipts; live Gemini extraction stays outside CI."
        ),
        "findings": findings,
    }