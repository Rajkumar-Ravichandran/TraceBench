"""Import portable Skillgrade summary.json extracts into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_skillgrade_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("skillgrade portable summary must be a JSON object")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("skillgrade portable summary run_id must be a non-empty string")
    eval_name = value.get("eval_name")
    if not isinstance(eval_name, str) or not eval_name.strip():
        raise InputError("skillgrade portable summary eval_name must be a non-empty string")
    threshold = value.get("pass_rate_threshold", 0.8)
    if type(threshold) not in (int, float) or not 0.0 <= float(threshold) <= 1.0:
        raise InputError("skillgrade portable summary pass_rate_threshold must be in [0, 1]")
    tasks = value.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise InputError("skillgrade portable summary tasks must be a non-empty array")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(tasks, start=1):
        where = f"skillgrade portable summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task = row.get("task")
        if not isinstance(task, str) or not task.strip():
            raise InputError(f"{where} task must be a non-empty string")
        if task in seen:
            raise InputError(f"duplicate task {task!r}")
        seen.add(task)
        pass_rate = row.get("pass_rate")
        if type(pass_rate) not in (int, float) or not 0.0 <= float(pass_rate) <= 1.0:
            raise InputError(f"{where} pass_rate must be a number in [0, 1]")
        pass_pow_k = row.get("pass_pow_k")
        if pass_pow_k is not None and (
            type(pass_pow_k) not in (int, float) or not 0.0 <= float(pass_pow_k) <= 1.0
        ):
            raise InputError(f"{where} pass_pow_k must be a number in [0, 1] when provided")
        metadata = row.get("metadata")
        if metadata is not None and not isinstance(metadata, dict):
            raise InputError(f"{where} metadata must be an object when provided")
        detail = row.get("detail")
        if detail is not None and (not isinstance(detail, str) or not detail.strip()):
            raise InputError(f"{where} detail must be a non-empty string when provided")
        normalized.append({
            "task": task,
            "pass_rate": float(pass_rate),
            "pass_pow_k": float(pass_pow_k) if pass_pow_k is not None else None,
            "metadata": metadata or {},
            "detail": detail,
        })
    return {
        "run_id": run_id,
        "eval_name": eval_name,
        "pass_rate_threshold": float(threshold),
        "tasks": normalized,
    }


def relai_audit_from_skillgrade_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_skillgrade_portable_summary(report)
    threshold = validated["pass_rate_threshold"]
    failures = [
        row for row in validated["tasks"]
        if row["pass_rate"] < threshold
    ]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        category = str(row["metadata"].get("category", "task"))
        detail = row.get("detail") or f"pass_rate={row['pass_rate']:.3f} < threshold={threshold:.2f}"
        pow_note = ""
        if row["pass_pow_k"] is not None:
            pow_note = f"; pass_pow_k={row['pass_pow_k']:.3f}"
        findings.append({
            "id": row["task"].replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"skillgrade-task:{category}",
            "confidence": "high",
            "mechanism": (
                "Portable Skillgrade summary import (offline); no skillgrade CLI or Docker in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"eval={validated['eval_name']}; task={row['task']}; {detail}{pow_note}"[:200],
            }],
            "source": "tracebench.skillgrade-discover-import",
        })
    gate_status = "pass" if not failures else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.skillgrade-discover-import",
        "benchmark_id": validated["run_id"],
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Export from skillgrade --format=json summary.json (EvalReport[]); map tasks below threshold."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }