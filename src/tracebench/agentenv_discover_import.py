"""Import portable Scale AgentEnv task eval rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AE_SCHEMA = "agentenv.task_eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "verifier_fail",
    "deploy_fail",
    "sandbox_error",
    "timeout",
    "protocol_error",
    "plugin_missing",
    "agent_error",
    "inconclusive",
})


def load_agentenv_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agentenv portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agentenv portable summary schema_version must be 1")
    report_schema = value.get("ae_schema", _AE_SCHEMA)
    if report_schema != _AE_SCHEMA:
        raise InputError(f"agentenv portable summary ae_schema must be {_AE_SCHEMA!r}")
    run_id = value.get("run_id")
    bundle_id = value.get("bundle_id")
    runner_label = value.get("runner_label")
    for label, field in (("run_id", run_id), ("bundle_id", bundle_id), ("runner_label", runner_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agentenv portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agentenv portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agentenv portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "passed_tasks", "episode_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"agentenv portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    passed_tasks = summary["passed_tasks"]
    shortfall_count = summary["episode_shortfall_count"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("agentenv portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("agentenv portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    shortfalls = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"agentenv portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        passed = row.get("passed")
        episodes_planned = row.get("episodes_planned")
        episodes_completed = row.get("episodes_completed")
        verifier_pass_threshold = row.get("verifier_pass_threshold")
        verifier_score = row.get("verifier_score")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if type(episodes_planned) is not int or episodes_planned < 1:
            raise InputError(f"{where} episodes_planned must be a positive int")
        if type(episodes_completed) is not int or episodes_completed < 0:
            raise InputError(f"{where} episodes_completed must be a non-negative int")
        if episodes_completed > episodes_planned:
            raise InputError(f"{where} episodes_completed cannot exceed episodes_planned")
        if not isinstance(verifier_pass_threshold, (int, float)):
            raise InputError(f"{where} verifier_pass_threshold must be a number")
        threshold = float(verifier_pass_threshold)
        if threshold < 0 or threshold > 1:
            raise InputError(f"{where} verifier_pass_threshold must be in [0, 1]")
        if passed:
            passed_seen += 1
            if episodes_completed < episodes_planned:
                raise InputError(f"{where} passed tasks require episodes_completed == episodes_planned")
            if not isinstance(verifier_score, (int, float)):
                raise InputError(f"{where} verifier_score required when passed is true")
            score = float(verifier_score)
            if score < threshold:
                raise InputError(f"{where} passed tasks require verifier_score >= verifier_pass_threshold")
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap_verdict or failure_summary")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a scored AgentEnv gap verdict when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary must be a non-empty string when passed is false")
            if episodes_completed < episodes_planned:
                shortfalls += 1
            if gap_verdict == "verifier_fail":
                if not isinstance(verifier_score, (int, float)):
                    raise InputError(f"{where} verifier_fail requires verifier_score")
                if float(verifier_score) >= threshold:
                    raise InputError(f"{where} verifier_fail requires verifier_score below threshold")
        tasks.append({
            "task_id": task_id.strip(),
            "passed": passed,
            "episodes_planned": episodes_planned,
            "episodes_completed": episodes_completed,
            "verifier_pass_threshold": threshold,
            "verifier_score": float(verifier_score) if isinstance(verifier_score, (int, float)) else None,
            "gap_verdict": gap_verdict,
            "failure_summary": failure_summary.strip() if isinstance(failure_summary, str) else None,
        })
    if passed_seen != passed_tasks:
        raise InputError("agentenv portable summary summary.passed_tasks must match task_results")
    if shortfalls != shortfall_count:
        raise InputError("agentenv portable summary episode_shortfall_count must match incomplete episodes")
    if passed_tasks > task_count:
        raise InputError("agentenv portable summary passed_tasks cannot exceed task_count")
    if gate_verdict == "pass" and passed_tasks < task_count:
        raise InputError("agentenv portable summary gate_verdict pass requires all tasks to pass")
    return {
        "run_id": run_id.strip(),
        "bundle_id": bundle_id.strip(),
        "runner_label": runner_label.strip(),
        "ae_schema": _AE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "passed_tasks": passed_tasks,
            "episode_shortfall_count": shortfall_count,
        },
        "task_results": tasks,
    }


def relai_audit_from_agentenv_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agentenv_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        ep_note = f"; episodes={row['episodes_completed']}/{row['episodes_planned']}"
        score_note = ""
        if row["verifier_score"] is not None:
            score_note = f"; verifier={row['verifier_score']:.2f}"
        conf = "high" if gap in {"verifier_fail", "deploy_fail", "protocol_error", "plugin_missing"} else "medium"
        findings.append({
            "id": f"ae_{row['task_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"agentenv:{gap}:{row['task_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable agentenv.task_eval_rollup/v1 from agent-env task run distill; "
                "no Docker gateway or HF bundle downloads in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"bundle={validated['bundle_id']}; runner={validated['runner_label']}; "
                    f"{gap}: {row['failure_summary'][:72]}{ep_note}{score_note}"
                )[:200],
            }],
            "source": "tracebench.agentenv-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["passed_tasks"] == summary["task_count"]
        and summary["episode_shortfall_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.agentenv-discover-import",
        "benchmark_id": f"agentenv:{validated['bundle_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest AgentEnv bundle task verifier rollups before shipping environment RL claims; "
            "pairs with Harbor, NeMo Gym, and agent-eval-loop portfolio discover paths."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }