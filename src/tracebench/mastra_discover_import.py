"""Import portable Mastra workflow-step rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MASTRA_SCHEMA = "mastra.workflow_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "step_shortfall",
    "branch_miss_spike",
    "workflow_ceiling",
    "inconclusive",
})


def load_mastra_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("mastra portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("mastra portable summary schema_version must be 1")
    report_schema = value.get("mastra_schema", _MASTRA_SCHEMA)
    if report_schema != _MASTRA_SCHEMA:
        raise InputError(
            f"mastra portable summary mastra_schema must be {_MASTRA_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    workflow_id = value.get("workflow_id")
    runtime_profile = value.get("runtime_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("workflow_id", workflow_id),
        ("runtime_profile", runtime_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"mastra portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("mastra portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("mastra portable summary summary.gate_verdict must be pass or fail")
    steps_completed_ceiling = summary.get("steps_completed_ceiling")
    if type(steps_completed_ceiling) is not int or steps_completed_ceiling < 1:
        raise InputError(
            "mastra portable summary summary.steps_completed_ceiling must be a positive int"
        )
    for key in ("step_count", "steps_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"mastra portable summary summary.{key} must be a non-negative int")
    step_count = summary["step_count"]
    steps_passed = summary["steps_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("workflow_step_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("mastra portable summary workflow_step_results must be a non-empty array")
    if len(raw_rows) != step_count:
        raise InputError(
            "mastra portable summary workflow_step_results length must match summary.step_count"
        )
    steps: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"mastra portable summary workflow_step_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        step_key = row.get("step_key")
        steps_budget = row.get("steps_budget")
        steps_completed = row.get("steps_completed")
        branch_checks_budget = row.get("branch_checks_budget")
        branch_checks_passed = row.get("branch_checks_passed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(step_key, str) or not step_key.strip():
            raise InputError(f"{where} step_key must be a non-empty string")
        if step_key in seen:
            raise InputError(f"duplicate step_key {step_key!r}")
        seen.add(step_key)
        if type(steps_budget) is not int or steps_budget < 1:
            raise InputError(f"{where} steps_budget must be a positive int")
        if type(steps_completed) is not int or steps_completed < 0:
            raise InputError(f"{where} steps_completed must be a non-negative int")
        if type(branch_checks_budget) is not int or branch_checks_budget < 1:
            raise InputError(f"{where} branch_checks_budget must be a positive int")
        if type(branch_checks_passed) is not int or branch_checks_passed < 0:
            raise InputError(f"{where} branch_checks_passed must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            steps_completed >= steps_budget
            and branch_checks_passed >= branch_checks_budget
            and steps_completed <= steps_completed_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Mastra workflow-step execution contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed steps must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "step_shortfall" and steps_completed >= steps_budget:
                raise InputError(f"{where} step_shortfall requires steps_completed < steps_budget")
            if gap_verdict == "branch_miss_spike" and branch_checks_passed >= branch_checks_budget:
                raise InputError(
                    f"{where} branch_miss_spike requires branch_checks_passed < branch_checks_budget"
                )
            if gap_verdict == "workflow_ceiling" and steps_completed <= steps_completed_ceiling:
                raise InputError(
                    f"{where} workflow_ceiling requires steps_completed above steps_completed_ceiling"
                )
        entry: dict[str, Any] = {
            "step_key": step_key.strip(),
            "steps_budget": steps_budget,
            "steps_completed": steps_completed,
            "branch_checks_budget": branch_checks_budget,
            "branch_checks_passed": branch_checks_passed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        steps.append(entry)
    if passed_seen != steps_passed:
        raise InputError("mastra portable summary steps_passed must match passed workflow-step rows")
    expected_shortfall = step_count - steps_passed
    if shortfall_count != expected_shortfall:
        raise InputError("mastra portable summary coverage_shortfall_count must equal failed steps")
    should_fail = steps_passed != step_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("mastra portable summary gate_verdict pass requires every workflow step covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("mastra portable summary gate_verdict fail requires workflow-step gaps")
    return {
        "run_id": run_id.strip(),
        "workflow_id": workflow_id.strip(),
        "runtime_profile": runtime_profile.strip(),
        "model_profile": model_profile.strip(),
        "mastra_schema": _MASTRA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "steps_completed_ceiling": steps_completed_ceiling,
            "step_count": step_count,
            "steps_passed": steps_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "workflow_step_results": steps,
    }


def relai_audit_from_mastra_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_mastra_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["steps_completed_ceiling"]
    for row in validated["workflow_step_results"]:
        if row["passed"]:
            continue
        key = row["step_key"]
        findings.append({
            "id": f"mastra_{key}"[:80],
            "kind": "risk",
            "pattern": f"mastra:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable mastra.workflow_rollup/v1 from Mastra workflow run distill; "
                "no live Mastra runtime traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "workflow_step_gap",
                "redacted_text": (
                    f"workflow={validated['workflow_id']}; runtime={validated['runtime_profile']}; "
                    f"model={validated['model_profile']}; "
                    f"steps={row['steps_completed']}/{row['steps_budget']} ceil={ceiling}; "
                    f"branch={row['branch_checks_passed']}/{row['branch_checks_budget']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.mastra-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"mastra portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.mastra-discover-import",
        "benchmark_id": (
            f"mastra:{validated['workflow_id']}:{validated['runtime_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Mastra per-workflow-step execution coverage before ship; "
            "each step needs full step budget, branch-check budget, and workflow step ceiling — "
            "not Google ADK session tools or LangGraph node interrupts if distinct."
        ),
        "findings": findings,
    }