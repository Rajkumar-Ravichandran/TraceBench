"""Import portable BrowseComp-Plus deep-research rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_STATUSES = frozenset({"completed", "failed", "max_tokens", "error", "unknown"})


def load_browsecomp_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("browsecomp portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("browsecomp portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("browsecomp portable summary run_id must be a non-empty string")
    benchmark_name = value.get("benchmark_name")
    if not isinstance(benchmark_name, str) or not benchmark_name.strip():
        raise InputError("browsecomp portable summary benchmark_name must be a non-empty string")
    agent_label = value.get("agent_label")
    if not isinstance(agent_label, str) or not agent_label.strip():
        raise InputError("browsecomp portable summary agent_label must be a non-empty string")
    retriever_label = value.get("retriever_label")
    if not isinstance(retriever_label, str) or not retriever_label.strip():
        raise InputError("browsecomp portable summary retriever_label must be a non-empty string")
    judge_mode = value.get("judge_mode", "offline_aggregate")
    if not isinstance(judge_mode, str) or not judge_mode.strip():
        raise InputError(
            "browsecomp portable summary judge_mode must be a non-empty string when provided"
        )
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("browsecomp portable summary summary must be an object")
    for key in ("total_tasks", "failed_tasks"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"browsecomp portable summary summary.{key} must be a non-negative int")
    successful_tasks = summary.get("successful_tasks")
    if successful_tasks is not None:
        if type(successful_tasks) is not int or successful_tasks < 0:
            raise InputError(
                "browsecomp portable summary summary.successful_tasks must be non-negative when provided"
            )
        if successful_tasks + summary["failed_tasks"] != summary["total_tasks"]:
            raise InputError("browsecomp portable summary task counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("browsecomp portable summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError(
            "browsecomp portable summary task_results length must match summary.total_tasks"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"browsecomp portable summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        query_id = row.get("query_id")
        success = row.get("success")
        status = row.get("status", "unknown")
        retrieved_doc_count = row.get("retrieved_doc_count")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if not isinstance(query_id, str) or not query_id.strip():
            raise InputError(f"{where} query_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if not isinstance(status, str) or status not in _STATUSES:
            raise InputError(f"{where} status must be one of {sorted(_STATUSES)}")
        if type(retrieved_doc_count) is not int or retrieved_doc_count < 0:
            raise InputError(f"{where} retrieved_doc_count must be a non-negative int")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        tool_call_total = row.get("tool_call_total")
        if tool_call_total is not None and (type(tool_call_total) is not int or tool_call_total < 0):
            raise InputError(f"{where} tool_call_total must be a non-negative int when provided")
        normalized.append({
            "task_id": task_id,
            "query_id": query_id,
            "success": success,
            "status": status,
            "retrieved_doc_count": retrieved_doc_count,
            "failure_reason": failure_reason,
            "tool_call_total": tool_call_total,
        })
    failed_count = sum(1 for row in normalized if not row["success"])
    if failed_count != summary["failed_tasks"]:
        raise InputError(
            "browsecomp portable summary summary.failed_tasks must equal count of success=false rows"
        )
    return {
        "run_id": run_id,
        "benchmark_name": benchmark_name,
        "agent_label": agent_label,
        "retriever_label": retriever_label,
        "judge_mode": judge_mode,
        "summary": summary,
        "task_results": normalized,
    }


def _false_success_without_retrieval(row: dict[str, Any]) -> bool:
    return row["success"] and row["retrieved_doc_count"] == 0


def relai_audit_from_browsecomp_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_browsecomp_portable_summary(report)
    findings: list[dict[str, Any]] = []
    pair = f"agent={validated['agent_label']}; retriever={validated['retriever_label']}"
    for row in validated["task_results"]:
        if not row["success"]:
            task_id = row["task_id"]
            detail = row.get("failure_reason") or f"status={row['status']}"
            findings.append({
                "id": f"fail_{task_id}"[:80],
                "kind": "risk",
                "pattern": "browsecomp-plus:task_fail",
                "confidence": "high",
                "mechanism": (
                    "Portable BrowseComp-Plus judge aggregate (offline); "
                    "no fixed corpus download or LLM judge in TraceBench CI."
                ),
                "excerpts": [{
                    "role": "failure_evidence",
                    "redacted_text": (
                        f"query={row['query_id']}; {pair}; "
                        f"retrieved_docs={row['retrieved_doc_count']}; {detail[:80]}"
                    ),
                }],
                "source": "tracebench.browsecomp-discover-import",
            })
        elif _false_success_without_retrieval(row):
            findings.append({
                "id": f"noret_{row['task_id']}"[:80],
                "kind": "risk",
                "pattern": "browsecomp-plus:false_success_no_retrieval",
                "confidence": "medium",
                "mechanism": (
                    "Marked correct offline but retrieved_doc_count=0 on fixed-corpus benchmark; "
                    "pairs portfolio abstain / evidence-ledgers gates."
                ),
                "excerpts": [{
                    "role": "failure_evidence",
                    "redacted_text": (
                        f"query={row['query_id']}; {pair}; "
                        "success=true with zero retrieved_docids"
                    ),
                }],
                "source": "tracebench.browsecomp-discover-import",
            })
    findings = findings[:_MAX_FINDINGS]
    gate_status = "pass" if not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.browsecomp-discover-import",
        "benchmark_id": f"{validated['benchmark_name']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Export after local evaluate_run.py aggregation; keep retriever_label stable "
            "to compare deep-research stacks. Pair fixed-corpus recall with KGA context-benchmark "
            "for warehouse tool-output retention."
        ),
        "findings": findings,
    }