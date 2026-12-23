"""Import portable Agno agent session eval rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AG_SCHEMA = "agno.session_eval_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "step_shortfall",
    "session_missing",
    "inconclusive",
})


def load_agno_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agno portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agno portable summary schema_version must be 1")
    report_schema = value.get("ag_schema", _AG_SCHEMA)
    if report_schema != _AG_SCHEMA:
        raise InputError(f"agno portable summary ag_schema must be {_AG_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_name = value.get("agent_name")
    team_mode = value.get("team_mode")
    for label, field in (
        ("run_id", run_id),
        ("agent_name", agent_name),
        ("team_mode", team_mode),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agno portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agno portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agno portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("agno portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("session_count", "sessions_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"agno portable summary summary.{key} must be a non-negative int")
    session_count = summary["session_count"]
    sessions_passed = summary["sessions_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("session_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("agno portable summary session_results must be a non-empty array")
    if len(raw_rows) != session_count:
        raise InputError("agno portable summary session_results length must match summary.session_count")
    sessions: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"agno portable summary session_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        session_key = row.get("session_key")
        steps_required = row.get("steps_required")
        steps_observed = row.get("steps_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(session_key, str) or not session_key.strip():
            raise InputError(f"{where} session_key must be a non-empty string")
        if session_key in seen:
            raise InputError(f"duplicate session_key {session_key!r}")
        seen.add(session_key)
        if type(steps_required) is not int or steps_required < 1:
            raise InputError(f"{where} steps_required must be a positive int")
        if type(steps_observed) is not int or steps_observed < 0:
            raise InputError(f"{where} steps_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if steps_observed > steps_required or pass_count > steps_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // steps_observed if steps_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/steps_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = steps_observed == steps_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match Agno session step coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed sessions must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "step_shortfall" and steps_observed >= steps_required:
                raise InputError(f"{where} step_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "session_key": session_key.strip(),
            "steps_required": steps_required,
            "steps_observed": steps_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        sessions.append(entry)
    if passed_seen != sessions_passed:
        raise InputError("agno portable summary sessions_passed must match passed session rows")
    expected_shortfall = session_count - sessions_passed
    if shortfall_count != expected_shortfall:
        raise InputError("agno portable summary coverage_shortfall_count must equal failed sessions")
    should_fail = sessions_passed != session_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("agno portable summary gate_verdict pass requires every session covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("agno portable summary gate_verdict fail requires session gaps")
    return {
        "run_id": run_id.strip(),
        "agent_name": agent_name.strip(),
        "team_mode": team_mode.strip(),
        "ag_schema": _AG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "session_count": session_count,
            "sessions_passed": sessions_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "session_results": sessions,
    }


def relai_audit_from_agno_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agno_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["session_results"]:
        if row["passed"]:
            continue
        key = row["session_key"]
        findings.append({
            "id": f"ag_{key}"[:80],
            "kind": "risk",
            "pattern": f"agno:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable agno.session_eval_rollup/v1 from Agno team session distill; "
                "no Agno AgentOS traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "session_eval_gap",
                "redacted_text": (
                    f"agent={validated['agent_name']}; mode={validated['team_mode']}; "
                    f"rate={row['pass_rate_milli']}/{floor}; "
                    f"steps={row['pass_count']}/{row['steps_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.agno-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"agno portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.agno-discover-import",
        "benchmark_id": f"agno:{validated['agent_name']}:{validated['team_mode']}:{validated['run_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Agno per-session tool-step coverage before ship; "
            "each team-mode session needs full step window and pass-rate floor — not one-shot demo traces."
        ),
        "findings": findings,
    }