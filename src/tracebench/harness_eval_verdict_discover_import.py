"""Import portable harness eval verdict summaries into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_TERMINAL_FAIL = frozenset({"fail", "error"})


def load_harness_eval_verdict_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("harness eval verdict summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("harness eval verdict summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("harness eval verdict summary run_id must be a non-empty string")
    target_label = value.get("target_label")
    if not isinstance(target_label, str) or not target_label.strip():
        raise InputError("harness eval verdict summary target_label must be a non-empty string")
    task_id = value.get("task_id")
    if not isinstance(task_id, str) or not task_id.strip():
        raise InputError("harness eval verdict summary task_id must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("harness eval verdict summary summary must be an object")
    for key in ("total_evaluators", "passed", "failed", "inconclusive", "errors"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"harness eval verdict summary summary.{key} must be a non-negative int")
    total = summary["total_evaluators"]
    if summary["passed"] + summary["failed"] + summary["inconclusive"] + summary["errors"] != total:
        raise InputError("harness eval verdict summary status counts must sum to total_evaluators")
    results = value.get("evaluator_results")
    if not isinstance(results, list) or not results:
        raise InputError("harness eval verdict summary evaluator_results must be a non-empty array")
    if len(results) != total:
        raise InputError("harness eval verdict summary evaluator_results length must match total_evaluators")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(results, start=1):
        where = f"harness eval verdict summary evaluator {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        eval_id = row.get("evaluator_id")
        status = row.get("status")
        if not isinstance(eval_id, str) or not eval_id.strip():
            raise InputError(f"{where} evaluator_id must be a non-empty string")
        if eval_id in seen:
            raise InputError(f"duplicate evaluator_id {eval_id!r}")
        seen.add(eval_id)
        if not isinstance(status, str) or not status.strip():
            raise InputError(f"{where} status must be a non-empty string")
        required = row.get("required", True)
        if type(required) is not bool:
            raise InputError(f"{where} required must be a boolean when provided")
        explain = row.get("explain")
        if explain is not None and (not isinstance(explain, str) or not explain.strip()):
            raise InputError(f"{where} explain must be a non-empty string when provided")
        normalized.append({
            "evaluator_id": eval_id,
            "status": status.strip(),
            "required": required,
            "explain": explain,
        })
    return {
        "run_id": run_id,
        "target_label": target_label,
        "task_id": task_id,
        "summary": summary,
        "evaluator_results": normalized,
    }


def relai_audit_from_harness_eval_verdict(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_harness_eval_verdict_summary(report)
    failures = [
        row
        for row in validated["evaluator_results"]
        if row["required"] and row["status"] in _TERMINAL_FAIL
    ]
    inconclusive = [
        row
        for row in validated["evaluator_results"]
        if row["required"] and row["status"] == "inconclusive"
    ]
    findings = []
    task = validated["task_id"]
    for row in failures[:_MAX_FINDINGS]:
        detail = row.get("explain") or f"evaluator status={row['status']}"
        findings.append({
            "id": row["evaluator_id"].replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"harness-eval:{task}",
            "confidence": "high",
            "mechanism": (
                "Portable harness eval verdict import (offline); declarative eval specs run outside TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task}; evaluator={row['evaluator_id']}; "
                    f"target={validated['target_label']}; {detail[:96]}"
                ),
            }],
            "source": "tracebench.harness-eval-verdict-discover-import",
        })
    for row in inconclusive[: max(0, _MAX_FINDINGS - len(findings))]:
        findings.append({
            "id": f"{row['evaluator_id']}_inconclusive"[:80],
            "kind": "risk",
            "pattern": f"harness-eval:{task}",
            "confidence": "medium",
            "mechanism": "Required evaluator returned inconclusive; metrics missing or ambiguous.",
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task}; evaluator={row['evaluator_id']}; status=inconclusive"
                ),
            }],
            "source": "tracebench.harness-eval-verdict-discover-import",
        })
    blocking = bool(failures or inconclusive)
    gate_status = "pass" if not blocking else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.harness-eval-verdict-discover-import",
        "benchmark_id": f"harness-eval:{task}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Map declarative harness eval verdict JSON to discover; full replay/eval CLIs stay outside CI."
        ),
        "findings": findings,
    }