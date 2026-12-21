"""Import portable DataAgentBench (DAB) validation summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_dab_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("dab portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("dab portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("dab portable summary run_id must be a non-empty string")
    benchmark_name = value.get("benchmark_name")
    if not isinstance(benchmark_name, str) or not benchmark_name.strip():
        raise InputError("dab portable summary benchmark_name must be a non-empty string")
    agent_label = value.get("agent_label")
    if not isinstance(agent_label, str) or not agent_label.strip():
        raise InputError("dab portable summary agent_label must be a non-empty string")
    hints_used = value.get("hints_used")
    if hints_used is not None and type(hints_used) is not bool:
        raise InputError("dab portable summary hints_used must be a boolean when provided")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("dab portable summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"dab portable summary summary.{key} must be a non-negative int")
    successful_tasks = summary.get("successful_tasks")
    if successful_tasks is not None:
        if type(successful_tasks) is not int or successful_tasks < 0:
            raise InputError(
                "dab portable summary summary.successful_tasks must be non-negative when provided"
            )
        if successful_tasks + summary["failed_tasks"] != summary["total_tasks"]:
            raise InputError("dab portable summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("dab portable summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError("dab portable summary task_results length must match summary.total_tasks")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"dab portable summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        success = row.get("success")
        dataset = row.get("dataset")
        query_id = row.get("query_id")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if not isinstance(dataset, str) or not dataset.strip():
            raise InputError(f"{where} dataset must be a non-empty string")
        if not isinstance(query_id, str) or not query_id.strip():
            raise InputError(f"{where} query_id must be a non-empty string")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        pass_rate_runs = row.get("pass_rate_runs")
        if pass_rate_runs is not None and (
            not isinstance(pass_rate_runs, (int, float)) or pass_rate_runs < 0 or pass_rate_runs > 1
        ):
            raise InputError(f"{where} pass_rate_runs must be in [0, 1] when provided")
        normalized.append({
            "task_id": task_id,
            "success": success,
            "dataset": dataset,
            "query_id": query_id,
            "failure_reason": failure_reason,
            "pass_rate_runs": pass_rate_runs,
        })
    return {
        "run_id": run_id,
        "benchmark_name": benchmark_name,
        "agent_label": agent_label,
        "hints_used": hints_used,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_dab_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_dab_portable_summary(report)
    failures = [row for row in validated["task_results"] if not row["success"]]
    findings = []
    bench = validated["benchmark_name"]
    hints = validated.get("hints_used")
    hints_note = "; hints_used=true" if hints else ""
    for row in failures[:_MAX_FINDINGS]:
        task_id = row["task_id"]
        dataset = row["dataset"]
        detail = row.get("failure_reason") or "validate.py did not accept final answer"
        rate = row.get("pass_rate_runs")
        rate_note = f"; pass_rate_runs={rate}" if rate is not None else ""
        findings.append({
            "id": task_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"dab:{dataset}",
            "confidence": "high",
            "mechanism": (
                "Portable DataAgentBench validation summary (offline); "
                "no DAB databases or agent replay in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task_id}; agent={validated['agent_label']}; "
                    f"{detail[:96]}{rate_note}{hints_note}"
                ),
            }],
            "source": "tracebench.dab-discover-import",
        })
    failed = validated["summary"]["failed_tasks"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.dab-discover-import",
        "benchmark_id": f"{bench}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Aggregate per-query pass@1 after local validate.py; pair with KGA warehouse "
            "context-benchmark for tool-output retention on passing SQL paths."
        ),
        "findings": findings,
    }