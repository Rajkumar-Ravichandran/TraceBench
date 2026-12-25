"""Import portable Swarms swarm member rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SWARMS_SCHEMA = "swarms.swarm_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "duty_shortfall",
    "collab_miss_spike",
    "swarm_ceiling",
    "inconclusive",
})


def load_swarms_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("swarms portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("swarms portable summary schema_version must be 1")
    report_schema = value.get("swarms_schema", _SWARMS_SCHEMA)
    if report_schema != _SWARMS_SCHEMA:
        raise InputError(f"swarms portable summary swarms_schema must be {_SWARMS_SCHEMA!r}")
    run_id = value.get("run_id")
    swarm_id = value.get("swarm_id")
    topology_profile = value.get("topology_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("swarm_id", swarm_id),
        ("topology_profile", topology_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"swarms portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("swarms portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("swarms portable summary summary.gate_verdict must be pass or fail")
    duties_fulfilled_ceiling = summary.get("duties_fulfilled_ceiling")
    if type(duties_fulfilled_ceiling) is not int or duties_fulfilled_ceiling < 1:
        raise InputError(
            "swarms portable summary summary.duties_fulfilled_ceiling must be a positive int"
        )
    for key in ("member_count", "members_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"swarms portable summary summary.{key} must be a non-negative int")
    member_count = summary["member_count"]
    members_passed = summary["members_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("member_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("swarms portable summary member_results must be a non-empty array")
    if len(raw_rows) != member_count:
        raise InputError(
            "swarms portable summary member_results length must match summary.member_count"
        )
    members: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"swarms portable summary member_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        member_id = row.get("member_id")
        duties_budget = row.get("duties_budget")
        duties_fulfilled = row.get("duties_fulfilled")
        collab_edges_budget = row.get("collab_edges_budget")
        collab_edges_active = row.get("collab_edges_active")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(member_id, str) or not member_id.strip():
            raise InputError(f"{where} member_id must be a non-empty string")
        if member_id in seen:
            raise InputError(f"duplicate member_id {member_id!r}")
        seen.add(member_id)
        if type(duties_budget) is not int or duties_budget < 1:
            raise InputError(f"{where} duties_budget must be a positive int")
        if type(duties_fulfilled) is not int or duties_fulfilled < 0:
            raise InputError(f"{where} duties_fulfilled must be a non-negative int")
        if type(collab_edges_budget) is not int or collab_edges_budget < 1:
            raise InputError(f"{where} collab_edges_budget must be a positive int")
        if type(collab_edges_active) is not int or collab_edges_active < 0:
            raise InputError(f"{where} collab_edges_active must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            duties_fulfilled >= duties_budget
            and collab_edges_active >= collab_edges_budget
            and duties_fulfilled <= duties_fulfilled_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Swarms member duty contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed members must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "duty_shortfall" and duties_fulfilled >= duties_budget:
                raise InputError(f"{where} duty_shortfall requires duties_fulfilled < duties_budget")
            if gap_verdict == "collab_miss_spike" and collab_edges_active >= collab_edges_budget:
                raise InputError(
                    f"{where} collab_miss_spike requires collab_edges_active < collab_edges_budget"
                )
            if gap_verdict == "swarm_ceiling" and duties_fulfilled <= duties_fulfilled_ceiling:
                raise InputError(
                    f"{where} swarm_ceiling requires duties_fulfilled above duties_fulfilled_ceiling"
                )
        entry: dict[str, Any] = {
            "member_id": member_id.strip(),
            "duties_budget": duties_budget,
            "duties_fulfilled": duties_fulfilled,
            "collab_edges_budget": collab_edges_budget,
            "collab_edges_active": collab_edges_active,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        members.append(entry)
    if passed_seen != members_passed:
        raise InputError("swarms portable summary members_passed must match passed member rows")
    expected_shortfall = member_count - members_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "swarms portable summary coverage_shortfall_count must equal failed members"
        )
    should_fail = members_passed != member_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("swarms portable summary gate_verdict pass requires every member covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("swarms portable summary gate_verdict fail requires member gaps")
    return {
        "run_id": run_id.strip(),
        "swarm_id": swarm_id.strip(),
        "topology_profile": topology_profile.strip(),
        "model_profile": model_profile.strip(),
        "swarms_schema": _SWARMS_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "duties_fulfilled_ceiling": duties_fulfilled_ceiling,
            "member_count": member_count,
            "members_passed": members_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "member_results": members,
    }


def relai_audit_from_swarms_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_swarms_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["duties_fulfilled_ceiling"]
    for row in validated["member_results"]:
        if row["passed"]:
            continue
        member = row["member_id"]
        findings.append({
            "id": f"swarms_{member}"[:80],
            "kind": "risk",
            "pattern": f"swarms:{row['gap_verdict']}:{member}",
            "confidence": "high",
            "mechanism": (
                "Portable swarms.swarm_rollup/v1 from kyegomez Swarms multi-agent orchestration; "
                "no live Swarms cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "swarm_member_gap",
                "redacted_text": (
                    f"swarm={validated['swarm_id']}; topo={validated['topology_profile'][:20]}; "
                    f"model={validated['model_profile']}; "
                    f"duties={row['duties_fulfilled']}/{row['duties_budget']} ceil={ceiling}; "
                    f"collab={row['collab_edges_active']}/{row['collab_edges_budget']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.swarms-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"swarms portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.swarms-discover-import",
        "benchmark_id": (
            f"swarms:{validated['swarm_id']}:{validated['topology_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Swarms per-member duty and collaboration graph coverage before ship; "
            "each member needs full duty budget, collab edge budget, and swarm duty ceiling — "
            "not Bee agent handoffs or Atomic capability slots."
        ),
        "findings": findings,
    }