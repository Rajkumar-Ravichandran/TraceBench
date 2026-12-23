"""Import portable SkillsBench / BenchFlow eval rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SB_SCHEMA = "skillsbench.eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_SKILL_MODES = frozenset({"with-skill", "without-skill", "baseline"})
_GAP_VERDICTS = frozenset({
    "skill_underuse",
    "skill_misread",
    "verifier_fail",
    "harness_error",
    "timeout",
    "not_reproduced",
})


def load_skillsbench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("skillsbench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("skillsbench portable summary schema_version must be 1")
    report_schema = value.get("sb_schema", _SB_SCHEMA)
    if report_schema != _SB_SCHEMA:
        raise InputError(f"skillsbench portable summary sb_schema must be {_SB_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_label = value.get("agent_label")
    skill_mode = value.get("skill_mode")
    for label, field in (("run_id", run_id), ("agent_label", agent_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"skillsbench portable summary {label} must be a non-empty string")
    if skill_mode not in _SKILL_MODES:
        raise InputError("skillsbench portable summary skill_mode must be with-skill, without-skill, or baseline")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("skillsbench portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("skillsbench portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "passed_tasks", "composition_fail_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"skillsbench portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    passed_tasks = summary["passed_tasks"]
    composition_fail_count = summary["composition_fail_count"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("skillsbench portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("skillsbench portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    composition_fails = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"skillsbench portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        passed = row.get("passed")
        composition_required = row.get("composition_required")
        skill_slugs = row.get("skill_slugs")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if type(composition_required) is not int or composition_required < 1:
            raise InputError(f"{where} composition_required must be a positive int")
        if not isinstance(skill_slugs, list) or not skill_slugs:
            raise InputError(f"{where} skill_slugs must be a non-empty array")
        slugs: list[str] = []
        for slug in skill_slugs:
            if not isinstance(slug, str) or not slug.strip():
                raise InputError(f"{where} skill_slugs entries must be non-empty strings")
            slugs.append(slug.strip())
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap_verdict or failure_summary")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a scored SkillsBench gap verdict when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary must be a non-empty string when passed is false")
            if composition_required >= 2:
                composition_fails += 1
        tasks.append({
            "task_id": task_id.strip(),
            "passed": passed,
            "composition_required": composition_required,
            "skill_slugs": slugs,
            "gap_verdict": gap_verdict,
            "failure_summary": failure_summary.strip() if isinstance(failure_summary, str) else None,
        })
    if passed_seen != passed_tasks:
        raise InputError("skillsbench portable summary summary.passed_tasks must match task_results")
    if composition_fails != composition_fail_count:
        raise InputError("skillsbench portable summary summary.composition_fail_count must match failed composition tasks")
    if passed_tasks > task_count:
        raise InputError("skillsbench portable summary passed_tasks cannot exceed task_count")
    risk = gate_verdict == "fail" or passed_tasks < task_count or composition_fail_count > 0
    if risk and gate_verdict == "pass" and passed_tasks < task_count:
        raise InputError("skillsbench portable summary gate_verdict pass requires all tasks to pass")
    return {
        "run_id": run_id.strip(),
        "agent_label": agent_label.strip(),
        "skill_mode": skill_mode,
        "sb_schema": _SB_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "passed_tasks": passed_tasks,
            "composition_fail_count": composition_fail_count,
        },
        "task_results": tasks,
    }


def relai_audit_from_skillsbench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_skillsbench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        skills_note = ",".join(row["skill_slugs"][:3])
        comp_note = f"; composition_required={row['composition_required']}"
        conf = "high" if gap in {"verifier_fail", "harness_error"} else "medium"
        findings.append({
            "id": f"sb_{row['task_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"skillsbench:{gap}:{row['task_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable skillsbench.eval_rollup/v1 from BenchFlow task eval distill; "
                "no benchflow or Modal sandbox in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"mode={validated['skill_mode']}; skills={skills_note}; "
                    f"{gap}: {row['failure_summary'][:96]}{comp_note}"
                )[:200],
            }],
            "source": "tracebench.skillsbench-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["passed_tasks"] == summary["task_count"]
        and summary["composition_fail_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.skillsbench-discover-import",
        "benchmark_id": f"skillsbench:{validated['run_id']}:{validated['agent_label']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest SkillsBench skill-composition eval rollups before shipping agent skill stacks; "
            "pairs with Harbor / NeMo Gym environment paths in the portfolio."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }