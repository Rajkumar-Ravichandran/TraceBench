"""Import portable AgentOps per-session monitoring rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AGENTOPS_SCHEMA = "agentops.session_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "step_coverage_shortfall",
    "tool_failure_spike",
    "session_duration_ceiling",
    "inconclusive",
})


def load_agentops_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agentops portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agentops portable summary schema_version must be 1")
    report_schema = value.get("agentops_schema", _AGENTOPS_SCHEMA)
    if report_schema != _AGENTOPS_SCHEMA:
        raise InputError(f"agentops portable summary agentops_schema must be {_AGENTOPS_SCHEMA!r}")
    run_id = value.get("run_id")
    project_id = value.get("project_id")
    deploy_env = value.get("deploy_env")
    agent_profile = value.get("agent_profile")
    for label, field in (
        ("run_id", run_id),
        ("project_id", project_id),
        ("deploy_env", deploy_env),
        ("agent_profile", agent_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agentops portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agentops portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agentops portable summary summary.gate_verdict must be pass or fail")
    session_duration_ceiling_ms = summary.get("session_duration_ceiling_ms")
    if type(session_duration_ceiling_ms) is not int or session_duration_ceiling_ms < 1:
        raise InputError(
            "agentops portable summary summary.session_duration_ceiling_ms "
            "must be a positive int"
        )
    for key in ("session_count", "sessions_passed", "readiness_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"agentops portable summary summary.{key} must be a non-negative int")
    session_count = summary["session_count"]
    sessions_passed = summary["sessions_passed"]
    shortfall_count = summary["readiness_shortfall_count"]
    raw_rows = value.get("session_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("agentops portable summary session_results must be a non-empty array")
    if len(raw_rows) != session_count:
        raise InputError(
            "agentops portable summary session_results length must match summary.session_count"
        )
    sessions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    ceiling = session_duration_ceiling_ms
    for index, row in enumerate(raw_rows, start=1):
        where = f"agentops portable summary session_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        session_key = row.get("session_key")
        step_coverage_budget = row.get("step_coverage_budget")
        step_count = row.get("step_count")
        tool_failure_rate_budget_milli = row.get("tool_failure_rate_budget_milli")
        tool_failure_rate_milli = row.get("tool_failure_rate_milli")
        duration_ms = row.get("duration_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(session_key, str) or not session_key.strip():
            raise InputError(f"{where} session_key must be a non-empty string")
        if session_key in seen:
            raise InputError(f"duplicate session_key {session_key!r}")
        seen.add(session_key)
        if type(step_coverage_budget) is not int or step_coverage_budget < 1:
            raise InputError(f"{where} step_coverage_budget must be a positive int")
        if type(step_count) is not int or step_count < 0:
            raise InputError(f"{where} step_count must be a non-negative int")
        if (
            type(tool_failure_rate_budget_milli) is not int
            or not 0 <= tool_failure_rate_budget_milli <= 1000
        ):
            raise InputError(
                f"{where} tool_failure_rate_budget_milli must be an int from 0 to 1000"
            )
        if type(tool_failure_rate_milli) is not int or not 0 <= tool_failure_rate_milli <= 1000:
            raise InputError(f"{where} tool_failure_rate_milli must be an int from 0 to 1000")
        if type(duration_ms) is not int or duration_ms < 0:
            raise InputError(f"{where} duration_ms must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            step_count >= step_coverage_budget
            and tool_failure_rate_milli <= tool_failure_rate_budget_milli
            and duration_ms <= ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match AgentOps per-session monitoring contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed session rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "step_coverage_shortfall" and step_count >= step_coverage_budget:
                raise InputError(
                    f"{where} step_coverage_shortfall requires step_count below "
                    "step_coverage_budget"
                )
            if gap_verdict == "tool_failure_spike" and not (
                step_count >= step_coverage_budget
                and tool_failure_rate_milli > tool_failure_rate_budget_milli
            ):
                raise InputError(
                    f"{where} tool_failure_spike requires step coverage met with "
                    "tool_failure_rate_milli above budget"
                )
            if gap_verdict == "session_duration_ceiling" and not (
                duration_ms > ceiling
                and step_count >= step_coverage_budget
                and tool_failure_rate_milli <= tool_failure_rate_budget_milli
            ):
                raise InputError(
                    f"{where} session_duration_ceiling requires duration_ms above ceiling "
                    "with step coverage and tool failure rate otherwise satisfied"
                )
        entry: dict[str, Any] = {
            "session_key": session_key.strip(),
            "step_coverage_budget": step_coverage_budget,
            "step_count": step_count,
            "tool_failure_rate_budget_milli": tool_failure_rate_budget_milli,
            "tool_failure_rate_milli": tool_failure_rate_milli,
            "duration_ms": duration_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        sessions.append(entry)
    if passed_seen != sessions_passed:
        raise InputError(
            "agentops portable summary sessions_passed must match passed session rows"
        )
    expected_shortfall = session_count - sessions_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "agentops portable summary readiness_shortfall_count must equal failed sessions"
        )
    should_fail = sessions_passed != session_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("agentops portable summary gate_verdict pass requires every session ready")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("agentops portable summary gate_verdict fail requires session gaps")
    return {
        "run_id": run_id.strip(),
        "project_id": project_id.strip(),
        "deploy_env": deploy_env.strip(),
        "agent_profile": agent_profile.strip(),
        "agentops_schema": _AGENTOPS_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "session_duration_ceiling_ms": ceiling,
            "session_count": session_count,
            "sessions_passed": sessions_passed,
            "readiness_shortfall_count": shortfall_count,
        },
        "session_results": sessions,
    }


def relai_audit_from_agentops_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agentops_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["session_duration_ceiling_ms"]
    for row in validated["session_results"]:
        if row["passed"]:
            continue
        key = row["session_key"]
        findings.append({
            "id": f"agentops_{key}"[:80],
            "kind": "risk",
            "pattern": f"agentops:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable agentops.session_rollup/v1 from AgentOps-AI/agentops session "
                "monitoring distill; no live AgentOps traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "agentops_session_gap",
                "redacted_text": (
                    f"project={validated['project_id'][:20]}; "
                    f"env={validated['deploy_env'][:16]}; "
                    f"profile={validated['agent_profile'][:24]}; "
                    f"steps={row['step_count']}/{row['step_coverage_budget']}; "
                    f"tool_fail_milli={row['tool_failure_rate_milli']}/"
                    f"{row['tool_failure_rate_budget_milli']}; "
                    f"duration_ms={row['duration_ms']}/{ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.agentops-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"agentops portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.agentops-discover-import",
        "benchmark_id": (
            f"agentops:{validated['project_id']}:{validated['deploy_env']}:"
            f"{validated['agent_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest AgentOps per-session step coverage, tool-call failure rate vs budget, "
            "and session duration vs ceiling before ship — not Langfuse score rows, "
            "Phoenix playground eval cases, or Helicone gateway property rollups."
        ),
        "findings": findings,
    }