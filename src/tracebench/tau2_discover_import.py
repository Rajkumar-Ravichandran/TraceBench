"""Import portable τ-bench (tau2) simulation summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_VALID_DOMAINS = frozenset({"airline", "retail", "telecom", "intake", "banking_knowledge"})


def load_tau2_portable_run_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("tau2 portable run summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("tau2 portable run summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("tau2 portable run summary run_id must be a non-empty string")
    benchmark = value.get("benchmark")
    if not isinstance(benchmark, str) or not benchmark.strip():
        raise InputError("tau2 portable run summary benchmark must be a non-empty string")
    language = value.get("language", "en")
    if not isinstance(language, str) or not language.strip():
        raise InputError("tau2 portable run summary language must be a non-empty string when provided")
    mode = value.get("mode", "text")
    if mode not in ("text", "voice"):
        raise InputError("tau2 portable run summary mode must be text or voice")
    agent_model = value.get("agent_model")
    if not isinstance(agent_model, str) or not agent_model.strip():
        raise InputError("tau2 portable run summary agent_model must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("tau2 portable run summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"tau2 portable run summary summary.{key} must be a non-negative int")
    successful_tasks = summary.get("successful_tasks")
    if successful_tasks is not None:
        if type(successful_tasks) is not int or successful_tasks < 0:
            raise InputError(
                "tau2 portable run summary summary.successful_tasks must be a non-negative int when provided"
            )
        if successful_tasks + summary["failed_tasks"] != summary["total_tasks"]:
            raise InputError("tau2 portable run summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("tau2 portable run summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError("tau2 portable run summary task_results length must match summary.total_tasks")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"tau2 portable run summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        success = row.get("success")
        domain = row.get("domain")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if not isinstance(domain, str) or domain not in _VALID_DOMAINS:
            raise InputError(
                f"{where} domain must be one of: {', '.join(sorted(_VALID_DOMAINS))}"
            )
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "task_id": task_id,
            "success": success,
            "domain": domain,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "benchmark": benchmark,
        "language": language,
        "mode": mode,
        "agent_model": agent_model,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_tau2_run_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_tau2_portable_run_summary(report)
    failures = [row for row in validated["task_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        task_id = row["task_id"]
        domain = row["domain"]
        detail = row.get("failure_reason") or "task reward not achieved"
        findings.append({
            "id": task_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"tau2-task:{domain}:{validated['language']}",
            "confidence": "high",
            "mechanism": (
                "Portable τ-bench simulation summary import (offline); no tau2 run or LLM judges in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task_id}; domain={domain}; mode={validated['mode']}; "
                    f"model={validated['agent_model']}; {detail[:96]}"
                ),
            }],
            "source": "tracebench.tau2-discover-import",
        })
    failed = validated["summary"]["failed_tasks"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.tau2-discover-import",
        "benchmark_id": f"{validated['benchmark']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with context-benchmark for tool-output recall; full τ-bench runs need API keys and simulators."
        ),
        "findings": findings,
    }