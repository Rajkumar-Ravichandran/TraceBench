"""Import portable AgentScope pipeline stage rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AGENTSCOPE_SCHEMA = "agentscope.pipeline_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "participant_shortfall",
    "routing_miss_spike",
    "pipeline_ceiling",
    "inconclusive",
})


def load_agentscope_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agentscope portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agentscope portable summary schema_version must be 1")
    report_schema = value.get("agentscope_schema", _AGENTSCOPE_SCHEMA)
    if report_schema != _AGENTSCOPE_SCHEMA:
        raise InputError(
            f"agentscope portable summary agentscope_schema must be {_AGENTSCOPE_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    pipeline_id = value.get("pipeline_id")
    distribution_profile = value.get("distribution_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("pipeline_id", pipeline_id),
        ("distribution_profile", distribution_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agentscope portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agentscope portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agentscope portable summary summary.gate_verdict must be pass or fail")
    messages_routed_ceiling = summary.get("messages_routed_ceiling")
    if type(messages_routed_ceiling) is not int or messages_routed_ceiling < 1:
        raise InputError(
            "agentscope portable summary summary.messages_routed_ceiling must be a positive int"
        )
    for key in ("stage_count", "stages_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"agentscope portable summary summary.{key} must be a non-negative int")
    stage_count = summary["stage_count"]
    stages_passed = summary["stages_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("stage_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("agentscope portable summary stage_results must be a non-empty array")
    if len(raw_rows) != stage_count:
        raise InputError(
            "agentscope portable summary stage_results length must match summary.stage_count"
        )
    stages: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"agentscope portable summary stage_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        stage_key = row.get("stage_key")
        participants_budget = row.get("participants_budget")
        participants_active = row.get("participants_active")
        messages_budget = row.get("messages_budget")
        messages_routed = row.get("messages_routed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(stage_key, str) or not stage_key.strip():
            raise InputError(f"{where} stage_key must be a non-empty string")
        if stage_key in seen:
            raise InputError(f"duplicate stage_key {stage_key!r}")
        seen.add(stage_key)
        if type(participants_budget) is not int or participants_budget < 1:
            raise InputError(f"{where} participants_budget must be a positive int")
        if type(participants_active) is not int or participants_active < 0:
            raise InputError(f"{where} participants_active must be a non-negative int")
        if type(messages_budget) is not int or messages_budget < 1:
            raise InputError(f"{where} messages_budget must be a positive int")
        if type(messages_routed) is not int or messages_routed < 0:
            raise InputError(f"{where} messages_routed must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            participants_active >= participants_budget
            and messages_routed >= messages_budget
            and messages_routed <= messages_routed_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match AgentScope pipeline stage participant routing contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed stages must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "participant_shortfall" and participants_active >= participants_budget:
                raise InputError(
                    f"{where} participant_shortfall requires participants_active < participants_budget"
                )
            if gap_verdict == "routing_miss_spike":
                if participants_active < participants_budget:
                    raise InputError(
                        f"{where} routing_miss_spike requires participants_active >= participants_budget"
                    )
                if messages_routed >= messages_budget:
                    raise InputError(
                        f"{where} routing_miss_spike requires messages_routed < messages_budget"
                    )
            if gap_verdict == "pipeline_ceiling":
                if participants_active < participants_budget:
                    raise InputError(
                        f"{where} pipeline_ceiling requires participants_active >= participants_budget"
                    )
                if messages_routed < messages_budget:
                    raise InputError(
                        f"{where} pipeline_ceiling requires messages_routed >= messages_budget"
                    )
                if messages_routed <= messages_routed_ceiling:
                    raise InputError(
                        f"{where} pipeline_ceiling requires messages_routed above "
                        "messages_routed_ceiling"
                    )
        entry: dict[str, Any] = {
            "stage_key": stage_key.strip(),
            "participants_budget": participants_budget,
            "participants_active": participants_active,
            "messages_budget": messages_budget,
            "messages_routed": messages_routed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        stages.append(entry)
    if passed_seen != stages_passed:
        raise InputError(
            "agentscope portable summary stages_passed must match passed pipeline stage rows"
        )
    expected_shortfall = stage_count - stages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "agentscope portable summary coverage_shortfall_count must equal failed stages"
        )
    should_fail = stages_passed != stage_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "agentscope portable summary gate_verdict pass requires every pipeline stage covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("agentscope portable summary gate_verdict fail requires pipeline gaps")
    return {
        "run_id": run_id.strip(),
        "pipeline_id": pipeline_id.strip(),
        "distribution_profile": distribution_profile.strip(),
        "model_profile": model_profile.strip(),
        "agentscope_schema": _AGENTSCOPE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "messages_routed_ceiling": messages_routed_ceiling,
            "stage_count": stage_count,
            "stages_passed": stages_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "stage_results": stages,
    }


def relai_audit_from_agentscope_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agentscope_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["messages_routed_ceiling"]
    for row in validated["stage_results"]:
        if row["passed"]:
            continue
        key = row["stage_key"]
        findings.append({
            "id": f"agentscope_{key}"[:80],
            "kind": "risk",
            "pattern": f"agentscope:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable agentscope.pipeline_rollup/v1 from modelscope AgentScope "
                "multi-agent pipeline distill; no live AgentScope cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "pipeline_stage_gap",
                "redacted_text": (
                    f"pipeline={validated['pipeline_id']}; "
                    f"dist={validated['distribution_profile'][:20]}; "
                    f"model={validated['model_profile']}; "
                    f"participants={row['participants_active']}/{row['participants_budget']}; "
                    f"messages={row['messages_routed']}/{row['messages_budget']} ceil={ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.agentscope-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"agentscope portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.agentscope-discover-import",
        "benchmark_id": (
            f"agentscope:{validated['pipeline_id']}:{validated['distribution_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest AgentScope per-pipeline-stage participant routing before ship; "
            "each stage needs full participant budget, message routing budget, and pipeline "
            "message ceiling — not IBM Bee agent roles."
        ),
        "findings": findings,
    }