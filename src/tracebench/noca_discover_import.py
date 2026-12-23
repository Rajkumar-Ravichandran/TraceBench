"""Import portable NVIDIA NOCA task eval rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_NOCA_SCHEMA = "noca.task_eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "requirement_unmet",
    "approval_denied",
    "stale_observation_refused",
    "tool_error",
    "policy_block",
    "incomplete_run",
    "inconclusive",
})


def load_noca_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("noca portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("noca portable summary schema_version must be 1")
    report_schema = value.get("noca_schema", _NOCA_SCHEMA)
    if report_schema != _NOCA_SCHEMA:
        raise InputError(f"noca portable summary noca_schema must be {_NOCA_SCHEMA!r}")
    run_id = value.get("run_id")
    benchmark_label = value.get("benchmark_label")
    sandbox_profile = value.get("sandbox_profile")
    for label, field in (
        ("run_id", run_id),
        ("benchmark_label", benchmark_label),
        ("sandbox_profile", sandbox_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"noca portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("noca portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("noca portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "passed_tasks", "approval_denial_count", "requirement_gap_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"noca portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    passed_tasks = summary["passed_tasks"]
    approval_denials = summary["approval_denial_count"]
    requirement_gaps = summary["requirement_gap_count"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("noca portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("noca portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    denial_seen = 0
    req_gap_seen = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"noca portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap_verdict or failure_summary")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a NOCA gap verdict when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary must be a non-empty string when passed is false")
            if gap_verdict == "approval_denied":
                denial_seen += 1
            if gap_verdict == "requirement_unmet":
                req_gap_seen += 1
        tasks.append({
            "task_id": task_id.strip(),
            "passed": passed,
            "gap_verdict": gap_verdict,
            "failure_summary": failure_summary.strip() if isinstance(failure_summary, str) else None,
        })
    if passed_seen != passed_tasks:
        raise InputError("noca portable summary summary.passed_tasks must match task_results")
    if denial_seen != approval_denials:
        raise InputError("noca portable summary approval_denial_count must match approval_denied rows")
    if req_gap_seen != requirement_gaps:
        raise InputError("noca portable summary requirement_gap_count must match requirement_unmet rows")
    if gate_verdict == "pass" and passed_tasks < task_count:
        raise InputError("noca portable summary gate_verdict pass requires all tasks to pass")
    return {
        "run_id": run_id.strip(),
        "benchmark_label": benchmark_label.strip(),
        "sandbox_profile": sandbox_profile.strip(),
        "noca_schema": _NOCA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "passed_tasks": passed_tasks,
            "approval_denial_count": approval_denials,
            "requirement_gap_count": requirement_gaps,
        },
        "task_results": tasks,
    }


def relai_audit_from_noca_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_noca_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        conf = "high" if gap in {"approval_denied", "requirement_unmet", "policy_block"} else "medium"
        findings.append({
            "id": f"noca_{row['task_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"noca:{gap}:{row['task_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable noca.task_eval_rollup/v1 from NOCA evidence-grounded task distill; "
                "no OpenShell sandboxes or VMs executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"bench={validated['benchmark_label']}; sandbox={validated['sandbox_profile']}; "
                    f"{gap}: {row['failure_summary'][:96]}"
                )[:200],
            }],
            "source": "tracebench.noca-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["passed_tasks"] == summary["task_count"]
        and not findings
    )
    return {
        "schema_version": 1,
        "producer": "tracebench.noca-discover-import",
        "benchmark_id": f"noca:{validated['benchmark_label']}:{validated['run_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest NOCA task completion and approval-policy gaps before computer-use ship; "
            "pairs with TraceBench noca-import ATIF path for trace-level regression gates."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }