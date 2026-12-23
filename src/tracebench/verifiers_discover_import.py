"""Import portable Prime Verifiers rollout rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_VRF_SCHEMA = "verifiers.rollout_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "rollout_shortfall",
    "episode_not_ok",
    "timeout",
    "env_error",
    "inconclusive",
})


def load_verifiers_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("verifiers portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("verifiers portable summary schema_version must be 1")
    report_schema = value.get("vrf_schema", _VRF_SCHEMA)
    if report_schema != _VRF_SCHEMA:
        raise InputError(f"verifiers portable summary vrf_schema must be {_VRF_SCHEMA!r}")
    run_id = value.get("run_id")
    env_id = value.get("env_id")
    harness_label = value.get("harness_label")
    for label, field in (("run_id", run_id), ("env_id", env_id), ("harness_label", harness_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"verifiers portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("verifiers portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("verifiers portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "tasks_fulfilled", "rollout_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"verifiers portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    tasks_fulfilled = summary["tasks_fulfilled"]
    shortfall_count = summary["rollout_shortfall_count"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("verifiers portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("verifiers portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    fulfilled_seen = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"verifiers portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        rollouts_required = row.get("rollouts_required")
        rollouts_completed = row.get("rollouts_completed")
        rollouts_ok = row.get("rollouts_ok")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(rollouts_required) is not int or rollouts_required < 1:
            raise InputError(f"{where} rollouts_required must be a positive int")
        if type(rollouts_completed) is not int or rollouts_completed < 0:
            raise InputError(f"{where} rollouts_completed must be a non-negative int")
        if type(rollouts_ok) is not int or rollouts_ok < 0:
            raise InputError(f"{where} rollouts_ok must be a non-negative int")
        if rollouts_completed > rollouts_required or rollouts_ok > rollouts_completed:
            raise InputError(f"{where} rollout counts must satisfy ok <= completed <= required")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = rollouts_ok == rollouts_required and rollouts_completed == rollouts_required
        if passed != should_pass:
            raise InputError(f"{where} passed must match fulfilled rollout plan contract")
        if passed:
            fulfilled_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "rollout_shortfall" and rollouts_completed >= rollouts_required:
                raise InputError(f"{where} rollout_shortfall requires completed < required")
            if gap_verdict == "episode_not_ok" and rollouts_ok >= rollouts_required:
                raise InputError(f"{where} episode_not_ok requires ok rollouts below required")
        entry: dict[str, Any] = {
            "task_id": task_id.strip(),
            "rollouts_required": rollouts_required,
            "rollouts_completed": rollouts_completed,
            "rollouts_ok": rollouts_ok,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tasks.append(entry)
    if fulfilled_seen != tasks_fulfilled:
        raise InputError("verifiers portable summary tasks_fulfilled must match passed task rows")
    expected_shortfall = task_count - tasks_fulfilled
    if shortfall_count != expected_shortfall:
        raise InputError("verifiers portable summary rollout_shortfall_count must equal failed tasks")
    should_fail = tasks_fulfilled != task_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("verifiers portable summary gate_verdict pass requires every task rollout plan fulfilled")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("verifiers portable summary gate_verdict fail requires rollout gaps")
    return {
        "run_id": run_id.strip(),
        "env_id": env_id.strip(),
        "harness_label": harness_label.strip(),
        "vrf_schema": _VRF_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "tasks_fulfilled": tasks_fulfilled,
            "rollout_shortfall_count": shortfall_count,
        },
        "task_results": tasks,
    }


def relai_audit_from_verifiers_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_verifiers_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        task_id = row["task_id"]
        findings.append({
            "id": f"vrf_{task_id}"[:80],
            "kind": "risk",
            "pattern": f"verifiers:{row['gap_verdict']}:{task_id}",
            "confidence": "high",
            "mechanism": (
                "Portable verifiers.rollout_rollup/v1 from Prime Verifiers plan_rollouts distill; "
                "no live env hub or provider traffic executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "rollout_gap",
                "redacted_text": (
                    f"env={validated['env_id']}; ok={row['rollouts_ok']}/{row['rollouts_required']}; "
                    f"{row['failure_summary'][:120]}"
                )[:200],
            }],
            "source": "tracebench.verifiers-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"verifiers portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.verifiers-discover-import",
        "benchmark_id": (
            f"verifiers:{validated['env_id']}:{validated['harness_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Prime Verifiers rollout-plan gaps before RL/eval ship; "
            "each task occurrence must complete num_rollouts ok episodes — not a single lucky pass."
        ),
        "findings": findings,
    }