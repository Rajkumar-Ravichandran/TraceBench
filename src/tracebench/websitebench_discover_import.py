"""Import portable WebsiteBench rebuild rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_WB_SCHEMA = "websitebench.rebuild_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "request_match_fail",
    "browser_ssim_fail",
    "browser_workflow_fail",
    "system_compile_fail",
    "security_isolation_fail",
    "reward_below_threshold",
    "underexploration",
    "inconclusive",
})
_TEST_GROUPS = frozenset({"request", "browser", "system"})


def load_websitebench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("websitebench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("websitebench portable summary schema_version must be 1")
    report_schema = value.get("wb_schema", _WB_SCHEMA)
    if report_schema != _WB_SCHEMA:
        raise InputError(f"websitebench portable summary wb_schema must be {_WB_SCHEMA!r}")
    run_id = value.get("run_id")
    dataset_label = value.get("dataset_label")
    agent_label = value.get("agent_label")
    for label, field in (("run_id", run_id), ("dataset_label", dataset_label), ("agent_label", agent_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"websitebench portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("websitebench portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("websitebench portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "passed_tasks", "hidden_case_fail_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"websitebench portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    passed_tasks = summary["passed_tasks"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("websitebench portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("websitebench portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"websitebench portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        site_label = row.get("site_label")
        reward_pct = row.get("reward_pct")
        passed = row.get("passed")
        hidden_cases_passed = row.get("hidden_cases_passed")
        hidden_cases_total = row.get("hidden_cases_total")
        dominant_fail_group = row.get("dominant_fail_group")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if not isinstance(site_label, str) or not site_label.strip():
            raise InputError(f"{where} site_label must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(reward_pct) is not int or reward_pct < 0 or reward_pct > 100:
            raise InputError(f"{where} reward_pct must be an int in [0, 100]")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if type(hidden_cases_passed) is not int or hidden_cases_passed < 0:
            raise InputError(f"{where} hidden_cases_passed must be a non-negative int")
        if type(hidden_cases_total) is not int or hidden_cases_total < 1:
            raise InputError(f"{where} hidden_cases_total must be a positive int")
        if hidden_cases_passed > hidden_cases_total:
            raise InputError(f"{where} hidden_cases_passed cannot exceed hidden_cases_total")
        entry: dict[str, Any] = {
            "task_id": task_id.strip(),
            "site_label": site_label.strip(),
            "reward_pct": reward_pct,
            "passed": passed,
            "hidden_cases_passed": hidden_cases_passed,
            "hidden_cases_total": hidden_cases_total,
        }
        if passed:
            passed_seen += 1
            if reward_pct < 50:
                raise InputError(f"{where} passed tasks require reward_pct >= 50 in sketch contract")
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a WebsiteBench gap when passed is false")
            if dominant_fail_group is not None and dominant_fail_group not in _TEST_GROUPS:
                raise InputError(f"{where} dominant_fail_group must be request, browser, or system when provided")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary must be a non-empty string when passed is false")
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()
            if dominant_fail_group is not None:
                entry["dominant_fail_group"] = dominant_fail_group
        tasks.append(entry)
    if passed_seen != passed_tasks:
        raise InputError("websitebench portable summary passed_tasks must match passed task rows")
    fail_rows = task_count - passed_seen
    hidden_fail = summary["hidden_case_fail_count"]
    if gate_verdict == "pass" and (fail_rows > 0 or hidden_fail > 0):
        raise InputError("websitebench portable summary gate_verdict pass requires no failing tasks")
    if gate_verdict == "fail" and fail_rows == 0:
        raise InputError("websitebench portable summary gate_verdict fail requires failing tasks")
    return {
        "run_id": run_id.strip(),
        "dataset_label": dataset_label.strip(),
        "agent_label": agent_label.strip(),
        "wb_schema": _WB_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "passed_tasks": passed_tasks,
            "hidden_case_fail_count": hidden_fail,
        },
        "task_results": tasks,
    }


def relai_audit_from_websitebench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_websitebench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        group = row.get("dominant_fail_group", "browser")
        conf = "high" if gap in {"security_isolation_fail", "system_compile_fail"} else "medium"
        findings.append({
            "id": f"wb_{row['task_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"websitebench:{gap}:{row['task_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable websitebench.rebuild_rollup/v1 from Harbor WebsiteBench hidden-case distill; "
                "no Docker browser rebuild or live SSIM verifier in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"site={row['site_label']}; reward_pct={row['reward_pct']}; "
                    f"cases={row['hidden_cases_passed']}/{row['hidden_cases_total']}; "
                    f"group={group}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.websitebench-discover-import",
        })
    gate_open = summary["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"websitebench portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.websitebench-discover-import",
        "benchmark_id": f"websitebench:{validated['dataset_label']}:{validated['run_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest WebsiteBench hidden Request/Browser/System gaps before browser-rebuild ship; "
            "pairs with harness-import-harbor-paired for paired harness A/B stats."
        ),
        "findings": findings,
    }