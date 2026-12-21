"""Import portable FrontierHarness Eval summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_frontier_harness_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("frontier harness portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("frontier harness portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("frontier harness portable summary run_id must be a non-empty string")
    benchmark_version = value.get("benchmark_version")
    if not isinstance(benchmark_version, str) or not benchmark_version.strip():
        raise InputError("frontier harness portable summary benchmark_version must be a non-empty string")
    harness = value.get("harness")
    if not isinstance(harness, str) or not harness.strip():
        raise InputError("frontier harness portable summary harness must be a non-empty string")
    model = value.get("model", "unknown")
    if not isinstance(model, str) or not model.strip():
        raise InputError("frontier harness portable summary model must be a non-empty string when provided")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("frontier harness portable summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"frontier harness portable summary summary.{key} must be a non-negative int")
    successful_tasks = summary.get("successful_tasks")
    if successful_tasks is not None:
        if type(successful_tasks) is not int or successful_tasks < 0:
            raise InputError(
                "frontier harness portable summary summary.successful_tasks must be non-negative when provided"
            )
        if successful_tasks + summary["failed_tasks"] != summary["total_tasks"]:
            raise InputError("frontier harness portable summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("frontier harness portable summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError(
            "frontier harness portable summary task_results length must match summary.total_tasks"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"frontier harness portable summary task {index}"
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
        category = row.get("category", "task")
        if not isinstance(category, str) or not category.strip():
            raise InputError(f"{where} category must be a non-empty string when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "task_id": task_id,
            "success": success,
            "category": category,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "benchmark_version": benchmark_version,
        "harness": harness,
        "model": model,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_frontier_harness_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_frontier_harness_portable_summary(report)
    failures = [row for row in validated["task_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        task_id = row["task_id"]
        category = row["category"]
        detail = row.get("failure_reason") or "task did not pass verifier"
        findings.append({
            "id": task_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"frontier-harness:{validated['benchmark_version']}:{category}",
            "confidence": "high",
            "mechanism": (
                "Portable FrontierHarness summary import (offline); no frontier harness replay in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task_id}; harness={validated['harness']}; model={validated['model']}; "
                    f"{detail[:96]}"
                ),
            }],
            "source": "tracebench.frontier-harness-discover-import",
        })
    failed = validated["summary"]["failed_tasks"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.frontier-harness-discover-import",
        "benchmark_id": f"{validated['benchmark_version']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with harness-import-harbor-paired and harness-benchmark; full FrontierHarness runs stay outside CI."
        ),
        "findings": findings,
    }