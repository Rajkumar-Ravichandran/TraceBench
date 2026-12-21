"""Import portable SanityHarness eval summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_TASK_STATUSES = frozenset({"pass", "partial_pass", "fail", "integrity_violation", "error"})


def load_sanityharness_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("sanity harness portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("sanity harness portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("sanity harness portable summary run_id must be a non-empty string")
    harness_version = value.get("harness_version")
    if not isinstance(harness_version, str) or not harness_version.strip():
        raise InputError("sanity harness portable summary harness_version must be a non-empty string")
    agent = value.get("agent")
    if not isinstance(agent, str) or not agent.strip():
        raise InputError("sanity harness portable summary agent must be a non-empty string")
    model = value.get("model", "unknown")
    if not isinstance(model, str) or not model.strip():
        raise InputError("sanity harness portable summary model must be a non-empty string when provided")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("sanity harness portable summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"sanity harness portable summary summary.{key} must be a non-negative int")
    successful_tasks = summary.get("successful_tasks")
    if successful_tasks is not None:
        if type(successful_tasks) is not int or successful_tasks < 0:
            raise InputError(
                "sanity harness portable summary summary.successful_tasks must be non-negative when provided"
            )
        if successful_tasks + summary["failed_tasks"] != summary["total_tasks"]:
            raise InputError("sanity harness portable summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("sanity harness portable summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError("sanity harness portable summary task_results length must match summary.total_tasks")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"sanity harness portable summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        success = row.get("success")
        status = row.get("status")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if not isinstance(status, str) or status not in _TASK_STATUSES:
            raise InputError(f"{where} status must be one of {sorted(_TASK_STATUSES)}")
        language = row.get("language", "unknown")
        if not isinstance(language, str) or not language.strip():
            raise InputError(f"{where} language must be a non-empty string when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        if success and status not in ("pass", "partial_pass"):
            raise InputError(f"{where} success=true requires status pass or partial_pass")
        if not success and status in ("pass", "partial_pass"):
            raise InputError(f"{where} success=false inconsistent with status {status!r}")
        normalized.append({
            "task_id": task_id,
            "success": success,
            "status": status,
            "language": language,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "harness_version": harness_version,
        "agent": agent,
        "model": model,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_sanityharness_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_sanityharness_portable_summary(report)
    failures = [row for row in validated["task_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        task_id = row["task_id"]
        language = row["language"]
        status = row["status"]
        detail = row.get("failure_reason") or f"status={status}"
        findings.append({
            "id": task_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"sanityharness:{validated['harness_version']}:{language}:{status}",
            "confidence": "high" if status == "integrity_violation" else "medium",
            "mechanism": (
                "Portable SanityHarness summary.json import (offline); no Docker eval replay in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task_id}; agent={validated['agent']}; model={validated['model']}; "
                    f"{detail[:96]}"
                ),
            }],
            "source": "tracebench.sanityharness-discover-import",
        })
    failed = validated["summary"]["failed_tasks"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.sanityharness-discover-import",
        "benchmark_id": f"sanityharness:{validated['harness_version']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with harbor-run-discover-import for Harbor-family harnesses; "
            "full sanity eval stays outside portfolio CI."
        ),
        "findings": findings,
    }