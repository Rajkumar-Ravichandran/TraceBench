"""Import portable crewAI crew-task rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CREW_SCHEMA = "crewai.crew_task_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "delegation_shortfall",
    "tool_error_spike",
    "human_gate_ceiling",
    "inconclusive",
})


def load_crewai_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("crewai portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("crewai portable summary schema_version must be 1")
    report_schema = value.get("crewai_schema", _CREW_SCHEMA)
    if report_schema != _CREW_SCHEMA:
        raise InputError(f"crewai portable summary crewai_schema must be {_CREW_SCHEMA!r}")
    run_id = value.get("run_id")
    crew_id = value.get("crew_id")
    process = value.get("process")
    manager_llm = value.get("manager_llm")
    for label, field in (
        ("run_id", run_id),
        ("crew_id", crew_id),
        ("process", process),
        ("manager_llm", manager_llm),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"crewai portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("crewai portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("crewai portable summary summary.gate_verdict must be pass or fail")
    max_human_input_blocks = summary.get("max_human_input_blocks", 2)
    if type(max_human_input_blocks) is not int or max_human_input_blocks < 0:
        raise InputError(
            "crewai portable summary summary.max_human_input_blocks must be a non-negative int"
        )
    for key in ("task_count", "tasks_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"crewai portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    tasks_passed = summary["tasks_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("crew_task_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("crewai portable summary crew_task_results must be a non-empty array")
    if len(raw_rows) != task_count:
        raise InputError(
            "crewai portable summary crew_task_results length must match summary.task_count"
        )
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"crewai portable summary crew_task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_key = row.get("task_key")
        tasks_required = row.get("tasks_required")
        tasks_delegated = row.get("tasks_delegated")
        tool_errors = row.get("tool_errors")
        human_input_blocks = row.get("human_input_blocks")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_key, str) or not task_key.strip():
            raise InputError(f"{where} task_key must be a non-empty string")
        if task_key in seen:
            raise InputError(f"duplicate task_key {task_key!r}")
        seen.add(task_key)
        if type(tasks_required) is not int or tasks_required < 1:
            raise InputError(f"{where} tasks_required must be a positive int")
        if type(tasks_delegated) is not int or tasks_delegated < 0:
            raise InputError(f"{where} tasks_delegated must be a non-negative int")
        if type(tool_errors) is not int or tool_errors < 0:
            raise InputError(f"{where} tool_errors must be a non-negative int")
        if type(human_input_blocks) is not int or human_input_blocks < 0:
            raise InputError(f"{where} human_input_blocks must be a non-negative int")
        if tasks_delegated > tasks_required:
            raise InputError(f"{where} tasks_delegated cannot exceed tasks_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            tasks_delegated == tasks_required
            and tool_errors == 0
            and human_input_blocks <= max_human_input_blocks
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match crewai crew-task delegation contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "delegation_shortfall" and tasks_delegated >= tasks_required:
                raise InputError(f"{where} delegation_shortfall requires delegated < required")
            if gap_verdict == "tool_error_spike" and tool_errors == 0:
                raise InputError(f"{where} tool_error_spike requires tool_errors > 0")
            if gap_verdict == "human_gate_ceiling" and human_input_blocks <= max_human_input_blocks:
                raise InputError(
                    f"{where} human_gate_ceiling requires human_input_blocks above max_human_input_blocks"
                )
        entry: dict[str, Any] = {
            "task_key": task_key.strip(),
            "tasks_required": tasks_required,
            "tasks_delegated": tasks_delegated,
            "tool_errors": tool_errors,
            "human_input_blocks": human_input_blocks,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tasks.append(entry)
    if passed_seen != tasks_passed:
        raise InputError("crewai portable summary tasks_passed must match passed crew-task rows")
    expected_shortfall = task_count - tasks_passed
    if shortfall_count != expected_shortfall:
        raise InputError("crewai portable summary coverage_shortfall_count must equal failed tasks")
    should_fail = tasks_passed != task_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("crewai portable summary gate_verdict pass requires every crew task covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("crewai portable summary gate_verdict fail requires crew-task gaps")
    return {
        "run_id": run_id.strip(),
        "crew_id": crew_id.strip(),
        "process": process.strip(),
        "manager_llm": manager_llm.strip(),
        "crewai_schema": _CREW_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_human_input_blocks": max_human_input_blocks,
            "task_count": task_count,
            "tasks_passed": tasks_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "crew_task_results": tasks,
    }


def relai_audit_from_crewai_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_crewai_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_human = validated["summary"]["max_human_input_blocks"]
    for row in validated["crew_task_results"]:
        if row["passed"]:
            continue
        key = row["task_key"]
        findings.append({
            "id": f"crew_{key}"[:80],
            "kind": "risk",
            "pattern": f"crewai:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable crewai.crew_task_rollup/v1 from Crew multi-agent run distill; "
                "no live crewAI traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "crew_task_gap",
                "redacted_text": (
                    f"crew={validated['crew_id']}; process={validated['process']}; "
                    f"manager={validated['manager_llm'][:24]}; "
                    f"delegated={row['tasks_delegated']}/{row['tasks_required']}; "
                    f"errors={row['tool_errors']}; "
                    f"human={row['human_input_blocks']}/{max_human}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.crewai-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"crewai portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.crewai-discover-import",
        "benchmark_id": (
            f"crewai:{validated['crew_id']}:{validated['process']}:"
            f"{validated['manager_llm']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest crewAI per-crew-task delegation coverage before ship; "
            "each Crew run needs full task delegation, zero tool-error spike, and human-gate ceiling — "
            "not Agno session steps, browser navigation, or smolagents code steps."
        ),
        "findings": findings,
    }