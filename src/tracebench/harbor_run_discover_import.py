"""Import portable Harbor run summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_harbor_portable_run_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("harbor portable run summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("harbor portable run summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("harbor portable run summary run_id must be a non-empty string")
    benchmark_id = value.get("benchmark_id")
    if not isinstance(benchmark_id, str) or not benchmark_id.strip():
        raise InputError("harbor portable run summary benchmark_id must be a non-empty string")
    model = value.get("model")
    if not isinstance(model, str) or not model.strip():
        raise InputError("harbor portable run summary model must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("harbor portable run summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"harbor portable run summary summary.{key} must be a non-negative int")
    successful_tasks = summary.get("successful_tasks")
    if successful_tasks is not None:
        if type(successful_tasks) is not int or successful_tasks < 0:
            raise InputError(
                "harbor portable run summary summary.successful_tasks must be a non-negative int when provided"
            )
        if successful_tasks + summary["failed_tasks"] != summary["total_tasks"]:
            raise InputError("harbor portable run summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("harbor portable run summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError("harbor portable run summary task_results length must match summary.total_tasks")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"harbor portable run summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        success = row.get("success")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        dataset = row.get("dataset", benchmark_id)
        if not isinstance(dataset, str) or not dataset.strip():
            raise InputError(f"{where} dataset must be a non-empty string when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        atif_status = row.get("atif_trajectory_status")
        if atif_status is not None and (not isinstance(atif_status, str) or not atif_status.strip()):
            raise InputError(f"{where} atif_trajectory_status must be a non-empty string when provided")
        normalized.append({
            "task_id": task_id,
            "success": success,
            "dataset": dataset,
            "failure_reason": failure_reason,
            "atif_trajectory_status": atif_status,
        })
    return {
        "run_id": run_id,
        "benchmark_id": benchmark_id,
        "model": model,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_harbor_run_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_harbor_portable_run_summary(report)
    failures = [row for row in validated["task_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        task_id = row["task_id"]
        dataset = row["dataset"]
        detail = row.get("failure_reason") or "harbor verifier did not pass"
        atif = row.get("atif_trajectory_status")
        atif_note = f"; atif_status={atif}" if atif else ""
        findings.append({
            "id": task_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"harbor-task:{dataset}",
            "confidence": "high",
            "mechanism": (
                "Portable Harbor run summary import (offline); no harbor run / sandbox in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"task={task_id}; model={validated['model']}; {detail[:100]}{atif_note}",
            }],
            "source": "tracebench.harbor-run-discover-import",
        })
    failed = validated["summary"]["failed_tasks"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.harbor-run-discover-import",
        "benchmark_id": f"{validated['benchmark_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with harness-import-harbor-paired for A/B stats; full Harbor runs stay outside CI."
        ),
        "findings": findings,
    }