"""Import portable RSI Eval trial summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_rsi_eval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("rsi eval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("rsi eval portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("rsi eval portable summary run_id must be a non-empty string")
    benchmark_name = value.get("benchmark_name")
    if not isinstance(benchmark_name, str) or not benchmark_name.strip():
        raise InputError("rsi eval portable summary benchmark_name must be a non-empty string")
    target_label = value.get("target_label")
    if not isinstance(target_label, str) or not target_label.strip():
        raise InputError("rsi eval portable summary target_label must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("rsi eval portable summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"rsi eval portable summary summary.{key} must be a non-negative int")
    successful_tasks = summary.get("successful_tasks")
    if successful_tasks is not None:
        if type(successful_tasks) is not int or successful_tasks < 0:
            raise InputError(
                "rsi eval portable summary summary.successful_tasks must be non-negative when provided"
            )
        if successful_tasks + summary["failed_tasks"] != summary["total_tasks"]:
            raise InputError("rsi eval portable summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("rsi eval portable summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError("rsi eval portable summary task_results length must match summary.total_tasks")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"rsi eval portable summary task {index}"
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
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        reward = row.get("reward")
        if reward is not None and not isinstance(reward, (int, float)):
            raise InputError(f"{where} reward must be a number when provided")
        normalized.append({
            "task_id": task_id,
            "success": success,
            "failure_reason": failure_reason,
            "reward": reward,
        })
    return {
        "run_id": run_id,
        "benchmark_name": benchmark_name,
        "target_label": target_label,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_rsi_eval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_rsi_eval_portable_summary(report)
    failures = [row for row in validated["task_results"] if not row["success"]]
    findings = []
    bench = validated["benchmark_name"]
    for row in failures[:_MAX_FINDINGS]:
        task_id = row["task_id"]
        detail = row.get("failure_reason") or "verifier reward did not pass"
        reward = row.get("reward")
        reward_note = f"; reward={reward}" if reward is not None else ""
        findings.append({
            "id": task_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"rsi-eval:{bench}",
            "confidence": "high",
            "mechanism": (
                "Portable RSI Eval trial summary import (offline); no rsi-eval / Harbor replay in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task_id}; target={validated['target_label']}; "
                    f"{detail[:88]}{reward_note}"
                ),
            }],
            "source": "tracebench.rsi-eval-discover-import",
        })
    failed = validated["summary"]["failed_tasks"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.rsi-eval-discover-import",
        "benchmark_id": f"rsi-eval:{bench}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with harbor-run-discover-import for raw Harbor exports; "
            "full rsi-eval evaluate() runs stay outside portfolio CI."
        ),
        "findings": findings,
    }