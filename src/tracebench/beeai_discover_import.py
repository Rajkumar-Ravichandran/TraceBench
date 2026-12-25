"""Import portable Bee Agent Framework swarm role rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_BEEAI_SCHEMA = "beeai.agent_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "task_shortfall",
    "handoff_miss_spike",
    "swarm_ceiling",
    "inconclusive",
})


def load_beeai_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("beeai portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("beeai portable summary schema_version must be 1")
    report_schema = value.get("beeai_schema", _BEEAI_SCHEMA)
    if report_schema != _BEEAI_SCHEMA:
        raise InputError(f"beeai portable summary beeai_schema must be {_BEEAI_SCHEMA!r}")
    run_id = value.get("run_id")
    swarm_id = value.get("swarm_id")
    runtime_profile = value.get("runtime_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("swarm_id", swarm_id),
        ("runtime_profile", runtime_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"beeai portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("beeai portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("beeai portable summary summary.gate_verdict must be pass or fail")
    tasks_completed_ceiling = summary.get("tasks_completed_ceiling")
    if type(tasks_completed_ceiling) is not int or tasks_completed_ceiling < 1:
        raise InputError(
            "beeai portable summary summary.tasks_completed_ceiling must be a positive int"
        )
    for key in ("role_count", "roles_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"beeai portable summary summary.{key} must be a non-negative int")
    role_count = summary["role_count"]
    roles_passed = summary["roles_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("agent_role_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("beeai portable summary agent_role_results must be a non-empty array")
    if len(raw_rows) != role_count:
        raise InputError(
            "beeai portable summary agent_role_results length must match summary.role_count"
        )
    roles: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"beeai portable summary agent_role_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        agent_role = row.get("agent_role")
        tasks_budget = row.get("tasks_budget")
        tasks_completed = row.get("tasks_completed")
        handoffs_budget = row.get("handoffs_budget")
        handoffs_acknowledged = row.get("handoffs_acknowledged")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(agent_role, str) or not agent_role.strip():
            raise InputError(f"{where} agent_role must be a non-empty string")
        if agent_role in seen:
            raise InputError(f"duplicate agent_role {agent_role!r}")
        seen.add(agent_role)
        if type(tasks_budget) is not int or tasks_budget < 1:
            raise InputError(f"{where} tasks_budget must be a positive int")
        if type(tasks_completed) is not int or tasks_completed < 0:
            raise InputError(f"{where} tasks_completed must be a non-negative int")
        if type(handoffs_budget) is not int or handoffs_budget < 1:
            raise InputError(f"{where} handoffs_budget must be a positive int")
        if type(handoffs_acknowledged) is not int or handoffs_acknowledged < 0:
            raise InputError(f"{where} handoffs_acknowledged must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            tasks_completed >= tasks_budget
            and handoffs_acknowledged >= handoffs_budget
            and tasks_completed <= tasks_completed_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Bee agent-role execution contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed roles must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "task_shortfall" and tasks_completed >= tasks_budget:
                raise InputError(f"{where} task_shortfall requires tasks_completed < tasks_budget")
            if gap_verdict == "handoff_miss_spike" and handoffs_acknowledged >= handoffs_budget:
                raise InputError(
                    f"{where} handoff_miss_spike requires handoffs_acknowledged < handoffs_budget"
                )
            if gap_verdict == "swarm_ceiling" and tasks_completed <= tasks_completed_ceiling:
                raise InputError(
                    f"{where} swarm_ceiling requires tasks_completed above tasks_completed_ceiling"
                )
        entry: dict[str, Any] = {
            "agent_role": agent_role.strip(),
            "tasks_budget": tasks_budget,
            "tasks_completed": tasks_completed,
            "handoffs_budget": handoffs_budget,
            "handoffs_acknowledged": handoffs_acknowledged,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        roles.append(entry)
    if passed_seen != roles_passed:
        raise InputError("beeai portable summary roles_passed must match passed agent-role rows")
    expected_shortfall = role_count - roles_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "beeai portable summary coverage_shortfall_count must equal failed agent roles"
        )
    should_fail = roles_passed != role_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "beeai portable summary gate_verdict pass requires every agent role covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("beeai portable summary gate_verdict fail requires agent-role gaps")
    return {
        "run_id": run_id.strip(),
        "swarm_id": swarm_id.strip(),
        "runtime_profile": runtime_profile.strip(),
        "model_profile": model_profile.strip(),
        "beeai_schema": _BEEAI_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "tasks_completed_ceiling": tasks_completed_ceiling,
            "role_count": role_count,
            "roles_passed": roles_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "agent_role_results": roles,
    }


def relai_audit_from_beeai_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_beeai_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["tasks_completed_ceiling"]
    for row in validated["agent_role_results"]:
        if row["passed"]:
            continue
        role = row["agent_role"]
        findings.append({
            "id": f"beeai_{role}"[:80],
            "kind": "risk",
            "pattern": f"beeai:{row['gap_verdict']}:{role}",
            "confidence": "high",
            "mechanism": (
                "Portable beeai.agent_rollup/v1 from IBM Bee Agent Framework swarm run; "
                "no live Bee runtime traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "agent_role_gap",
                "redacted_text": (
                    f"swarm={validated['swarm_id']}; runtime={validated['runtime_profile']}; "
                    f"model={validated['model_profile']}; "
                    f"tasks={row['tasks_completed']}/{row['tasks_budget']} ceil={ceiling}; "
                    f"handoffs={row['handoffs_acknowledged']}/{row['handoffs_budget']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.beeai-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"beeai portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.beeai-discover-import",
        "benchmark_id": (
            f"beeai:{validated['swarm_id']}:{validated['runtime_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Bee per-agent-role task and handoff coverage before ship; "
            "each role needs full task budget, handoff budget, and swarm task ceiling — "
            "not Mastra workflow steps or CAMEL society roles."
        ),
        "findings": findings,
    }