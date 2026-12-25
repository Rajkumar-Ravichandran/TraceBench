"""Import portable Zep session-episode graph rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ZEP_SCHEMA = "zep.session_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "fact_shortfall",
    "edge_overrun",
    "temporal_drift_ceiling",
    "inconclusive",
})


def load_zep_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("zep portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("zep portable summary schema_version must be 1")
    report_schema = value.get("zep_schema", _ZEP_SCHEMA)
    if report_schema != _ZEP_SCHEMA:
        raise InputError(f"zep portable summary zep_schema must be {_ZEP_SCHEMA!r}")
    run_id = value.get("run_id")
    user_id = value.get("user_id")
    session_id = value.get("session_id")
    graph_profile = value.get("graph_profile")
    for label, field in (
        ("run_id", run_id),
        ("user_id", user_id),
        ("session_id", session_id),
        ("graph_profile", graph_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"zep portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("zep portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("zep portable summary summary.gate_verdict must be pass or fail")
    temporal_drift_ceiling = summary.get("temporal_drift_ceiling")
    if isinstance(temporal_drift_ceiling, float):
        if not temporal_drift_ceiling.is_integer() or temporal_drift_ceiling < 0:
            raise InputError(
                "zep portable summary summary.temporal_drift_ceiling must be a non-negative int"
            )
        temporal_drift_ceiling = int(temporal_drift_ceiling)
    if type(temporal_drift_ceiling) is not int or temporal_drift_ceiling < 0:
        raise InputError(
            "zep portable summary summary.temporal_drift_ceiling must be a non-negative int"
        )
    for key in ("episode_count", "episodes_passed", "fact_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"zep portable summary summary.{key} must be a non-negative int")
    episode_count = summary["episode_count"]
    episodes_passed = summary["episodes_passed"]
    shortfall_count = summary["fact_shortfall_count"]
    raw_rows = value.get("episode_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("zep portable summary episode_results must be a non-empty array")
    if len(raw_rows) != episode_count:
        raise InputError(
            "zep portable summary episode_results length must match summary.episode_count"
        )
    episodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"zep portable summary episode_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        episode_key = row.get("episode_key")
        facts_required = row.get("facts_required")
        facts_linked = row.get("facts_linked")
        edges_budget = row.get("edges_budget")
        edges_observed = row.get("edges_observed")
        temporal_drift_hours = row.get("temporal_drift_hours")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(episode_key, str) or not episode_key.strip():
            raise InputError(f"{where} episode_key must be a non-empty string")
        if episode_key in seen:
            raise InputError(f"duplicate episode_key {episode_key!r}")
        seen.add(episode_key)
        if type(facts_required) is not int or facts_required < 1:
            raise InputError(f"{where} facts_required must be a positive int")
        if type(facts_linked) is not int or facts_linked < 0:
            raise InputError(f"{where} facts_linked must be a non-negative int")
        if type(edges_budget) is not int or edges_budget < 1:
            raise InputError(f"{where} edges_budget must be a positive int")
        if type(edges_observed) is not int or edges_observed < 0:
            raise InputError(f"{where} edges_observed must be a non-negative int")
        if isinstance(temporal_drift_hours, float):
            if not temporal_drift_hours.is_integer() or temporal_drift_hours < 0:
                raise InputError(f"{where} temporal_drift_hours must be a non-negative int")
            temporal_drift_hours = int(temporal_drift_hours)
        if type(temporal_drift_hours) is not int or temporal_drift_hours < 0:
            raise InputError(f"{where} temporal_drift_hours must be a non-negative int")
        if facts_linked > facts_required:
            raise InputError(f"{where} facts_linked cannot exceed facts_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            facts_linked == facts_required
            and edges_observed <= edges_budget
            and temporal_drift_hours <= temporal_drift_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Zep session episode graph contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed episodes must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "fact_shortfall" and facts_linked >= facts_required:
                raise InputError(f"{where} fact_shortfall requires linked below required")
            if gap_verdict == "edge_overrun" and edges_observed <= edges_budget:
                raise InputError(f"{where} edge_overrun requires observed above budget")
            if gap_verdict == "temporal_drift_ceiling" and temporal_drift_hours <= temporal_drift_ceiling:
                raise InputError(f"{where} temporal_drift_ceiling requires drift above ceiling")
        entry: dict[str, Any] = {
            "episode_key": episode_key.strip(),
            "facts_required": facts_required,
            "facts_linked": facts_linked,
            "edges_budget": edges_budget,
            "edges_observed": edges_observed,
            "temporal_drift_hours": temporal_drift_hours,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        episodes.append(entry)
    if passed_seen != episodes_passed:
        raise InputError("zep portable summary episodes_passed must match passed episode rows")
    expected_shortfall = episode_count - episodes_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "zep portable summary fact_shortfall_count must equal failed episode rows"
        )
    should_fail = episodes_passed != episode_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "zep portable summary gate_verdict pass requires every session episode covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("zep portable summary gate_verdict fail requires session episode gaps")
    return {
        "run_id": run_id.strip(),
        "user_id": user_id.strip(),
        "session_id": session_id.strip(),
        "graph_profile": graph_profile.strip(),
        "zep_schema": _ZEP_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "temporal_drift_ceiling": temporal_drift_ceiling,
            "episode_count": episode_count,
            "episodes_passed": episodes_passed,
            "fact_shortfall_count": shortfall_count,
        },
        "episode_results": episodes,
    }


def relai_audit_from_zep_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_zep_portable_summary(report)
    findings: list[dict[str, Any]] = []
    drift_ceiling = validated["summary"]["temporal_drift_ceiling"]
    for row in validated["episode_results"]:
        if row["passed"]:
            continue
        key = row["episode_key"]
        findings.append({
            "id": f"zep_{key}"[:80],
            "kind": "risk",
            "pattern": f"zep:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable zep.session_rollup/v1 from getzep/zep temporal knowledge graph memory; "
                "no live Zep API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "zep_episode_gap",
                "redacted_text": (
                    f"session={validated['session_id'][:24]}; "
                    f"user={validated['user_id'][:24]}; "
                    f"graph={validated['graph_profile'][:24]}; "
                    f"facts={row['facts_linked']}/{row['facts_required']}; "
                    f"edges={row['edges_observed']}/{row['edges_budget']}; "
                    f"drift_h={row['temporal_drift_hours']}/{drift_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.zep-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"zep portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.zep-discover-import",
        "benchmark_id": (
            f"zep:{validated['session_id']}:{validated['user_id']}:"
            f"{validated['graph_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Zep per-session-episode graph coverage before ship; "
            "each episode needs full fact linkage, graph edges within budget, and temporal drift "
            "at ceiling — not LangChain LCEL runnable steps or mem0 memory slots."
        ),
        "findings": findings,
    }