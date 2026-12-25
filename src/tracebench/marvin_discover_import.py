"""Import portable Marvin task rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MARVIN_SCHEMA = "marvin.task_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "subtask_shortfall",
    "tool_spike",
    "validation_ceiling",
    "inconclusive",
})


def load_marvin_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("marvin portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("marvin portable summary schema_version must be 1")
    report_schema = value.get("marvin_schema", _MARVIN_SCHEMA)
    if report_schema != _MARVIN_SCHEMA:
        raise InputError(f"marvin portable summary marvin_schema must be {_MARVIN_SCHEMA!r}")
    run_id = value.get("run_id")
    flow_id = value.get("flow_id")
    task_name = value.get("task_name")
    agent_profile = value.get("agent_profile")
    for label, field in (
        ("run_id", run_id),
        ("flow_id", flow_id),
        ("task_name", task_name),
        ("agent_profile", agent_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"marvin portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("marvin portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("marvin portable summary summary.gate_verdict must be pass or fail")
    max_tool_calls = summary.get("max_tool_calls", 6)
    max_validation_failures = summary.get("max_validation_failures", 1)
    if type(max_tool_calls) is not int or max_tool_calls < 0:
        raise InputError("marvin portable summary summary.max_tool_calls must be a non-negative int")
    if type(max_validation_failures) is not int or max_validation_failures < 0:
        raise InputError(
            "marvin portable summary summary.max_validation_failures must be a non-negative int"
        )
    for key in ("task_count", "tasks_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"marvin portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    tasks_passed = summary["tasks_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("task_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("marvin portable summary task_results must be a non-empty array")
    if len(raw_rows) != task_count:
        raise InputError(
            "marvin portable summary task_results length must match summary.task_count"
        )
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"marvin portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_key = row.get("task_key")
        subtasks_required = row.get("subtasks_required")
        subtasks_completed = row.get("subtasks_completed")
        tool_calls = row.get("tool_calls")
        validation_failures = row.get("validation_failures")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_key, str) or not task_key.strip():
            raise InputError(f"{where} task_key must be a non-empty string")
        if task_key in seen:
            raise InputError(f"duplicate task_key {task_key!r}")
        seen.add(task_key)
        if type(subtasks_required) is not int or subtasks_required < 1:
            raise InputError(f"{where} subtasks_required must be a positive int")
        if type(subtasks_completed) is not int or subtasks_completed < 0:
            raise InputError(f"{where} subtasks_completed must be a non-negative int")
        if type(tool_calls) is not int or tool_calls < 0:
            raise InputError(f"{where} tool_calls must be a non-negative int")
        if type(validation_failures) is not int or validation_failures < 0:
            raise InputError(f"{where} validation_failures must be a non-negative int")
        if subtasks_completed > subtasks_required:
            raise InputError(f"{where} subtasks_completed cannot exceed subtasks_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            subtasks_completed == subtasks_required
            and tool_calls <= max_tool_calls
            and validation_failures <= max_validation_failures
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match marvin task orchestration contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "subtask_shortfall" and subtasks_completed >= subtasks_required:
                raise InputError(f"{where} subtask_shortfall requires completed < required")
            if gap_verdict == "tool_spike" and tool_calls <= max_tool_calls:
                raise InputError(f"{where} tool_spike requires tool_calls above max_tool_calls")
            if gap_verdict == "validation_ceiling" and validation_failures <= max_validation_failures:
                raise InputError(
                    f"{where} validation_ceiling requires validation_failures above max_validation_failures"
                )
        entry: dict[str, Any] = {
            "task_key": task_key.strip(),
            "subtasks_required": subtasks_required,
            "subtasks_completed": subtasks_completed,
            "tool_calls": tool_calls,
            "validation_failures": validation_failures,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tasks.append(entry)
    if passed_seen != tasks_passed:
        raise InputError("marvin portable summary tasks_passed must match passed task rows")
    expected_shortfall = task_count - tasks_passed
    if shortfall_count != expected_shortfall:
        raise InputError("marvin portable summary coverage_shortfall_count must equal failed tasks")
    should_fail = tasks_passed != task_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("marvin portable summary gate_verdict pass requires every task covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("marvin portable summary gate_verdict fail requires task gaps")
    return {
        "run_id": run_id.strip(),
        "flow_id": flow_id.strip(),
        "task_name": task_name.strip(),
        "agent_profile": agent_profile.strip(),
        "marvin_schema": _MARVIN_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_tool_calls": max_tool_calls,
            "max_validation_failures": max_validation_failures,
            "task_count": task_count,
            "tasks_passed": tasks_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "task_results": tasks,
    }


def relai_audit_from_marvin_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_marvin_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_tools = validated["summary"]["max_tool_calls"]
    max_val = validated["summary"]["max_validation_failures"]
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        key = row["task_key"]
        findings.append({
            "id": f"marvin_{key}"[:80],
            "kind": "risk",
            "pattern": f"marvin:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable marvin.task_rollup/v1 from Prefect Marvin orchestration distill; "
                "no live Marvin traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "marvin_task_gap",
                "redacted_text": (
                    f"flow={validated['flow_id']}; task={validated['task_name']}; "
                    f"agent={validated['agent_profile'][:24]}; "
                    f"subtasks={row['subtasks_completed']}/{row['subtasks_required']}; "
                    f"tools={row['tool_calls']}/{max_tools}; "
                    f"val_fail={row['validation_failures']}/{max_val}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.marvin-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"marvin portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.marvin-discover-import",
        "benchmark_id": (
            f"marvin:{validated['flow_id']}:{validated['task_name']}:"
            f"{validated['agent_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Marvin per-task orchestration coverage before ship; "
            "each flow needs full subtask completion, tool-call ceiling, and validation budget — "
            "not BAML function schema rows, Guardrails validator rails, or crew delegation steps."
        ),
        "findings": findings,
    }