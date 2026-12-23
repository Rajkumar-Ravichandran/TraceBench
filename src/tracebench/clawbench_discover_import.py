"""Import portable ClawBench browser-task rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CB_SCHEMA = "clawbench.task_eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "judge_fail",
    "request_check_fail",
    "trajectory_drift",
    "site_unreachable",
    "timeout",
    "harness_error",
    "inconclusive",
})
_MIN_EVIDENCE_LAYERS = 3


def load_clawbench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("clawbench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("clawbench portable summary schema_version must be 1")
    report_schema = value.get("cb_schema", _CB_SCHEMA)
    if report_schema != _CB_SCHEMA:
        raise InputError(f"clawbench portable summary cb_schema must be {_CB_SCHEMA!r}")
    run_id = value.get("run_id")
    suite_label = value.get("suite_label")
    agent_label = value.get("agent_label")
    for label, field in (("run_id", run_id), ("suite_label", suite_label), ("agent_label", agent_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"clawbench portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("clawbench portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("clawbench portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "passed_tasks", "request_check_fail_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"clawbench portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    passed_tasks = summary["passed_tasks"]
    request_fails = summary["request_check_fail_count"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("clawbench portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("clawbench portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    request_fail_seen = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"clawbench portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        life_category = row.get("life_category")
        passed = row.get("passed")
        evidence_layers_scored = row.get("evidence_layers_scored")
        request_checks_passed = row.get("request_checks_passed")
        request_checks_total = row.get("request_checks_total")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if not isinstance(life_category, str) or not life_category.strip():
            raise InputError(f"{where} life_category must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if type(evidence_layers_scored) is not int or evidence_layers_scored < 0 or evidence_layers_scored > 5:
            raise InputError(f"{where} evidence_layers_scored must be an int from 0 to 5")
        if type(request_checks_passed) is not int or request_checks_passed < 0:
            raise InputError(f"{where} request_checks_passed must be a non-negative int")
        if type(request_checks_total) is not int or request_checks_total < 1:
            raise InputError(f"{where} request_checks_total must be a positive int")
        if request_checks_passed > request_checks_total:
            raise InputError(f"{where} request_checks_passed cannot exceed request_checks_total")
        if passed:
            passed_seen += 1
            if evidence_layers_scored < _MIN_EVIDENCE_LAYERS:
                raise InputError(f"{where} passed tasks require evidence_layers_scored >= {_MIN_EVIDENCE_LAYERS}")
            if request_checks_passed < request_checks_total:
                raise InputError(f"{where} passed tasks require all request checks to pass")
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap_verdict or failure_summary")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a scored ClawBench gap verdict when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary must be a non-empty string when passed is false")
            if gap_verdict == "request_check_fail" or request_checks_passed < request_checks_total:
                request_fail_seen += 1
        tasks.append({
            "task_id": task_id.strip(),
            "life_category": life_category.strip(),
            "passed": passed,
            "evidence_layers_scored": evidence_layers_scored,
            "request_checks_passed": request_checks_passed,
            "request_checks_total": request_checks_total,
            "gap_verdict": gap_verdict,
            "failure_summary": failure_summary.strip() if isinstance(failure_summary, str) else None,
        })
    if passed_seen != passed_tasks:
        raise InputError("clawbench portable summary summary.passed_tasks must match task_results")
    if request_fail_seen != request_fails:
        raise InputError("clawbench portable summary request_check_fail_count must match failed request checks")
    if passed_tasks > task_count:
        raise InputError("clawbench portable summary passed_tasks cannot exceed task_count")
    if gate_verdict == "pass" and passed_tasks < task_count:
        raise InputError("clawbench portable summary gate_verdict pass requires all tasks to pass")
    return {
        "run_id": run_id.strip(),
        "suite_label": suite_label.strip(),
        "agent_label": agent_label.strip(),
        "cb_schema": _CB_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "passed_tasks": passed_tasks,
            "request_check_fail_count": request_fails,
        },
        "task_results": tasks,
    }


def relai_audit_from_clawbench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_clawbench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        req = f"; requests={row['request_checks_passed']}/{row['request_checks_total']}"
        ev = f"; evidence_layers={row['evidence_layers_scored']}/5"
        conf = "high" if gap in {"judge_fail", "request_check_fail", "site_unreachable"} else "medium"
        findings.append({
            "id": f"cb_{row['task_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"clawbench:{gap}:{row['task_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable clawbench.task_eval_rollup/v1 from ClawBench live-site task distill; "
                "no Docker browser runs or judges in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"suite={validated['suite_label']}; category={row['life_category']}; "
                    f"{gap}: {row['failure_summary'][:64]}{req}{ev}"
                )[:200],
            }],
            "source": "tracebench.clawbench-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["passed_tasks"] == summary["task_count"]
        and summary["request_check_fail_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.clawbench-discover-import",
        "benchmark_id": f"clawbench:{validated['suite_label']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest ClawBench request-check and judge rollups before shipping everyday browser-agent claims; "
            "pairs with WebsiteBench Harbor imports and claw-eval Pass^3 stats."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }