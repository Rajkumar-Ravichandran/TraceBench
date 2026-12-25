"""Import portable ControlFlow task rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CONTROLFLOW_SCHEMA = "controlflow.task_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "field_shortfall",
    "dependency_miss_spike",
    "flow_ceiling",
    "inconclusive",
})


def load_controlflow_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("controlflow portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("controlflow portable summary schema_version must be 1")
    report_schema = value.get("controlflow_schema", _CONTROLFLOW_SCHEMA)
    if report_schema != _CONTROLFLOW_SCHEMA:
        raise InputError(
            f"controlflow portable summary controlflow_schema must be {_CONTROLFLOW_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    flow_id = value.get("flow_id")
    runner_profile = value.get("runner_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("flow_id", flow_id),
        ("runner_profile", runner_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"controlflow portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("controlflow portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("controlflow portable summary summary.gate_verdict must be pass or fail")
    fields_populated_ceiling = summary.get("fields_populated_ceiling")
    if type(fields_populated_ceiling) is not int or fields_populated_ceiling < 1:
        raise InputError(
            "controlflow portable summary summary.fields_populated_ceiling must be a positive int"
        )
    for key in ("task_count", "tasks_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"controlflow portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    tasks_passed = summary["tasks_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("task_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("controlflow portable summary task_results must be a non-empty array")
    if len(raw_rows) != task_count:
        raise InputError(
            "controlflow portable summary task_results length must match summary.task_count"
        )
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"controlflow portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_key = row.get("task_key")
        fields_budget = row.get("fields_budget")
        fields_populated = row.get("fields_populated")
        downstream_deps_budget = row.get("downstream_deps_budget")
        downstream_deps_satisfied = row.get("downstream_deps_satisfied")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_key, str) or not task_key.strip():
            raise InputError(f"{where} task_key must be a non-empty string")
        if task_key in seen:
            raise InputError(f"duplicate task_key {task_key!r}")
        seen.add(task_key)
        if type(fields_budget) is not int or fields_budget < 1:
            raise InputError(f"{where} fields_budget must be a positive int")
        if type(fields_populated) is not int or fields_populated < 0:
            raise InputError(f"{where} fields_populated must be a non-negative int")
        if type(downstream_deps_budget) is not int or downstream_deps_budget < 1:
            raise InputError(f"{where} downstream_deps_budget must be a positive int")
        if type(downstream_deps_satisfied) is not int or downstream_deps_satisfied < 0:
            raise InputError(f"{where} downstream_deps_satisfied must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            fields_populated >= fields_budget
            and downstream_deps_satisfied >= downstream_deps_budget
            and fields_populated <= fields_populated_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match ControlFlow flow-task contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "field_shortfall" and fields_populated >= fields_budget:
                raise InputError(f"{where} field_shortfall requires fields_populated < fields_budget")
            if gap_verdict == "dependency_miss_spike" and (
                downstream_deps_satisfied >= downstream_deps_budget
            ):
                raise InputError(
                    f"{where} dependency_miss_spike requires downstream_deps_satisfied "
                    "< downstream_deps_budget"
                )
            if gap_verdict == "flow_ceiling" and fields_populated <= fields_populated_ceiling:
                raise InputError(
                    f"{where} flow_ceiling requires fields_populated above fields_populated_ceiling"
                )
        entry: dict[str, Any] = {
            "task_key": task_key.strip(),
            "fields_budget": fields_budget,
            "fields_populated": fields_populated,
            "downstream_deps_budget": downstream_deps_budget,
            "downstream_deps_satisfied": downstream_deps_satisfied,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tasks.append(entry)
    if passed_seen != tasks_passed:
        raise InputError("controlflow portable summary tasks_passed must match passed task rows")
    expected_shortfall = task_count - tasks_passed
    if shortfall_count != expected_shortfall:
        raise InputError("controlflow portable summary coverage_shortfall_count must equal failed tasks")
    should_fail = tasks_passed != task_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("controlflow portable summary gate_verdict pass requires every task covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("controlflow portable summary gate_verdict fail requires task gaps")
    return {
        "run_id": run_id.strip(),
        "flow_id": flow_id.strip(),
        "runner_profile": runner_profile.strip(),
        "model_profile": model_profile.strip(),
        "controlflow_schema": _CONTROLFLOW_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "fields_populated_ceiling": fields_populated_ceiling,
            "task_count": task_count,
            "tasks_passed": tasks_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "task_results": tasks,
    }


def relai_audit_from_controlflow_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_controlflow_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["fields_populated_ceiling"]
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        key = row["task_key"]
        findings.append({
            "id": f"controlflow_{key}"[:80],
            "kind": "risk",
            "pattern": f"controlflow:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable controlflow.task_rollup/v1 from Prefect ControlFlow flow distill; "
                "no live ControlFlow traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "controlflow_task_gap",
                "redacted_text": (
                    f"flow={validated['flow_id']}; runner={validated['runner_profile'][:24]}; "
                    f"model={validated['model_profile'][:24]}; "
                    f"fields={row['fields_populated']}/{row['fields_budget']}; "
                    f"deps={row['downstream_deps_satisfied']}/{row['downstream_deps_budget']}; "
                    f"ceiling={ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.controlflow-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"controlflow portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.controlflow-discover-import",
        "benchmark_id": (
            f"controlflow:{validated['flow_id']}:{validated['runner_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest ControlFlow per-flow-task context and dependency coverage before ship; "
            "each task needs field population budget and downstream dependency satisfaction "
            "under the flow ceiling — not Mastra workflow-step rows or Marvin orchestration tasks."
        ),
        "findings": findings,
    }