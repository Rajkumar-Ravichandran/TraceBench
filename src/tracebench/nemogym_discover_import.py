"""Import portable NVIDIA NeMo Gym eval rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_NG_SCHEMA = "nemogym.eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "verifier_fail",
    "harness_error",
    "sandbox_error",
    "timeout",
    "tool_call_fail",
    "inconclusive",
})


def load_nemogym_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("nemogym portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("nemogym portable summary schema_version must be 1")
    report_schema = value.get("ng_schema", _NG_SCHEMA)
    if report_schema != _NG_SCHEMA:
        raise InputError(f"nemogym portable summary ng_schema must be {_NG_SCHEMA!r}")
    run_id = value.get("run_id")
    environment_id = value.get("environment_id")
    harness_label = value.get("harness_label")
    for label, field in (("run_id", run_id), ("environment_id", environment_id), ("harness_label", harness_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"nemogym portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("nemogym portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("nemogym portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "passed_tasks", "confidence_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"nemogym portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    passed_tasks = summary["passed_tasks"]
    shortfall_count = summary["confidence_shortfall_count"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("nemogym portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("nemogym portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    shortfalls = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"nemogym portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        passed = row.get("passed")
        repeats_required = row.get("repeats_required")
        repeats_passed = row.get("repeats_passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if type(repeats_required) is not int or repeats_required < 1:
            raise InputError(f"{where} repeats_required must be a positive int")
        if type(repeats_passed) is not int or repeats_passed < 0:
            raise InputError(f"{where} repeats_passed must be a non-negative int")
        if repeats_passed > repeats_required:
            raise InputError(f"{where} repeats_passed cannot exceed repeats_required")
        if passed:
            passed_seen += 1
            if repeats_passed < repeats_required:
                raise InputError(f"{where} passed tasks require repeats_passed == repeats_required")
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap_verdict or failure_summary")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a scored NeMo Gym gap verdict when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary must be a non-empty string when passed is false")
            if repeats_passed < repeats_required:
                shortfalls += 1
        tasks.append({
            "task_id": task_id.strip(),
            "passed": passed,
            "repeats_required": repeats_required,
            "repeats_passed": repeats_passed,
            "gap_verdict": gap_verdict,
            "failure_summary": failure_summary.strip() if isinstance(failure_summary, str) else None,
        })
    if passed_seen != passed_tasks:
        raise InputError("nemogym portable summary summary.passed_tasks must match task_results")
    if shortfalls != shortfall_count:
        raise InputError("nemogym portable summary confidence_shortfall_count must match repeat shortfalls")
    if passed_tasks > task_count:
        raise InputError("nemogym portable summary passed_tasks cannot exceed task_count")
    if gate_verdict == "pass" and passed_tasks < task_count:
        raise InputError("nemogym portable summary gate_verdict pass requires all tasks to pass")
    return {
        "run_id": run_id.strip(),
        "environment_id": environment_id.strip(),
        "harness_label": harness_label.strip(),
        "ng_schema": _NG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "passed_tasks": passed_tasks,
            "confidence_shortfall_count": shortfall_count,
        },
        "task_results": tasks,
    }


def relai_audit_from_nemogym_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_nemogym_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        rep_note = f"; repeats={row['repeats_passed']}/{row['repeats_required']}"
        conf = "high" if gap in {"verifier_fail", "sandbox_error", "harness_error"} else "medium"
        findings.append({
            "id": f"ng_{row['task_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"nemogym:{gap}:{row['task_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable nemogym.eval_rollup/v1 from NeMo Gym environment eval distill; "
                "no nemo-gym servers or sandboxes in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"env={validated['environment_id']}; harness={validated['harness_label']}; "
                    f"{gap}: {row['failure_summary'][:88]}{rep_note}"
                )[:200],
            }],
            "source": "tracebench.nemogym-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["passed_tasks"] == summary["task_count"]
        and summary["confidence_shortfall_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.nemogym-discover-import",
        "benchmark_id": f"nemogym:{validated['environment_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest NeMo Gym repeat-aware eval rollups before shipping agent environment claims; "
            "pairs with Harbor and SkillsBench portfolio discover paths."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }