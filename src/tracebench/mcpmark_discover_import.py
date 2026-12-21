"""Import portable MCPMark evaluation summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_mcpmark_portable_report(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("mcpmark portable report must be a JSON object")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("mcpmark portable report run_id must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("mcpmark portable report summary must be an object")
    for key in ("total_tasks", "successful_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"mcpmark portable report summary.{key} must be a non-negative int")
    if summary["successful_tasks"] + summary["failed_tasks"] != summary["total_tasks"]:
        raise InputError("mcpmark portable report summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("mcpmark portable report task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError("mcpmark portable report task_results length must match summary.total_tasks")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"mcpmark portable report task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_name = row.get("task_name")
        success = row.get("success")
        if not isinstance(task_name, str) or not task_name.strip():
            raise InputError(f"{where} task_name must be a non-empty string")
        if task_name in seen:
            raise InputError(f"duplicate task_name {task_name!r}")
        seen.add(task_name)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        category_id = row.get("category_id", "unknown")
        if not isinstance(category_id, str) or not category_id.strip():
            raise InputError(f"{where} category_id must be a non-empty string when provided")
        verification_error = row.get("verification_error")
        if verification_error is not None and (
            not isinstance(verification_error, str) or not verification_error.strip()
        ):
            raise InputError(f"{where} verification_error must be a non-empty string when provided")
        normalized.append({
            "task_name": task_name,
            "success": success,
            "category_id": category_id,
            "verification_error": verification_error,
        })
    mcpmark_verified = value.get("mcpmark_verified")
    if mcpmark_verified is not None and type(mcpmark_verified) is not bool:
        raise InputError("mcpmark portable report mcpmark_verified must be a boolean when provided")
    return {
        "run_id": run_id,
        "model_name": value.get("model_name", "unknown"),
        "mcpmark_verified": mcpmark_verified,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_mcpmark_report(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_mcpmark_portable_report(report)
    failures = [row for row in validated["task_results"] if not row["success"]]
    findings: list[dict[str, Any]] = []
    if validated.get("mcpmark_verified") is False:
        findings.append({
            "id": "mcpmark_deprecated_task_set",
            "kind": "risk",
            "pattern": "mcpmark:non_verified_task_set",
            "confidence": "medium",
            "mechanism": (
                "MCPMark Verified (Dec 2025) deprecates pre-Verified task versions; "
                "portable summaries must set mcpmark_verified=true for comparable discover cards."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"run_id={validated['run_id']}; mcpmark_verified=false; "
                    "scores not comparable to MCPMark Verified leaderboard"
                ),
            }],
            "source": "tracebench.mcpmark-discover-import",
        })
    for row in failures[:_MAX_FINDINGS]:
        task_name = row["task_name"]
        category = row["category_id"]
        detail = row.get("verification_error") or "task verifier did not pass"
        findings.append({
            "id": task_name.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"mcpmark-task:{category}",
            "confidence": "high",
            "mechanism": (
                "Portable MCPMark task summary import (offline); no MCP sandbox run in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"task={task_name}; verifier={detail[:120]}",
            }],
            "source": "tracebench.mcpmark-discover-import",
        })
    failed = validated["summary"]["failed_tasks"]
    gate_status = "pass" if failed == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.mcpmark-discover-import",
        "benchmark_id": validated["run_id"],
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with context/harness gates; full MCPMark Verified runs need isolated MCP sandboxes."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }