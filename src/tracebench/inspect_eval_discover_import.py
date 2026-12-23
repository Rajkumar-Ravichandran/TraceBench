"""Import portable Inspect AI eval summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_inspect_portable_run_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("inspect portable run summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("inspect portable run summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("inspect portable run summary run_id must be a non-empty string")
    eval_id = value.get("eval_id")
    if not isinstance(eval_id, str) or not eval_id.strip():
        raise InputError("inspect portable run summary eval_id must be a non-empty string")
    model = value.get("model")
    if not isinstance(model, str) or not model.strip():
        raise InputError("inspect portable run summary model must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("inspect portable run summary summary must be an object")
    for key in ("total_samples", "failed_samples"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"inspect portable run summary summary.{key} must be a non-negative int")
    successful_samples = summary.get("successful_samples")
    if successful_samples is not None:
        if type(successful_samples) is not int or successful_samples < 0:
            raise InputError(
                "inspect portable run summary summary.successful_samples must be a non-negative int when provided"
            )
        if successful_samples + summary["failed_samples"] != summary["total_samples"]:
            raise InputError("inspect portable run summary sample counts must sum to total_samples")
    sample_results = value.get("sample_results")
    if not isinstance(sample_results, list) or not sample_results:
        raise InputError("inspect portable run summary sample_results must be a non-empty array")
    if len(sample_results) != summary["total_samples"]:
        raise InputError(
            "inspect portable run summary sample_results length must match summary.total_samples"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(sample_results, start=1):
        where = f"inspect portable run summary sample {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        sample_id = row.get("sample_id")
        success = row.get("success")
        if not isinstance(sample_id, str) or not sample_id.strip():
            raise InputError(f"{where} sample_id must be a non-empty string")
        if sample_id in seen:
            raise InputError(f"duplicate sample_id {sample_id!r}")
        seen.add(sample_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        scorer = row.get("scorer", "default")
        if not isinstance(scorer, str) or not scorer.strip():
            raise InputError(f"{where} scorer must be a non-empty string when provided")
        epoch = row.get("epoch")
        if epoch is not None and (type(epoch) is not int or epoch < 0):
            raise InputError(f"{where} epoch must be a non-negative int when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "sample_id": sample_id,
            "success": success,
            "scorer": scorer,
            "epoch": epoch,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "eval_id": eval_id,
        "model": model,
        "summary": summary,
        "sample_results": normalized,
    }


def relai_audit_from_inspect_run_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_inspect_portable_run_summary(report)
    failures = [row for row in validated["sample_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        sample_id = row["sample_id"]
        scorer = row["scorer"]
        detail = row.get("failure_reason") or "inspect scorer below threshold"
        epoch = row.get("epoch")
        epoch_note = f"; epoch={epoch}" if epoch is not None else ""
        findings.append({
            "id": sample_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"inspect-eval:{validated['eval_id']}:{scorer}",
            "confidence": "high",
            "mechanism": (
                "Portable Inspect AI run summary import (offline); no inspect eval / sandbox in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"sample={sample_id}; model={validated['model']}; scorer={scorer}; "
                    f"{detail[:96]}{epoch_note}"
                ),
            }],
            "source": "tracebench.inspect-eval-discover-import",
        })
    failed = validated["summary"]["failed_samples"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.inspect-eval-discover-import",
        "benchmark_id": f"{validated['eval_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with agent-evals-lab discover-ship hub; full Inspect runs stay outside CI."
        ),
        "findings": findings,
    }