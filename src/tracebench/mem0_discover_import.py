"""Import portable mem0 memory-slot retention rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MEM0_SCHEMA = "mem0.memory_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "fact_shortfall",
    "recall_overrun",
    "staleness_ceiling",
    "inconclusive",
})


def load_mem0_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("mem0 portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("mem0 portable summary schema_version must be 1")
    report_schema = value.get("mem0_schema", _MEM0_SCHEMA)
    if report_schema != _MEM0_SCHEMA:
        raise InputError(f"mem0 portable summary mem0_schema must be {_MEM0_SCHEMA!r}")
    run_id = value.get("run_id")
    user_id = value.get("user_id")
    agent_id = value.get("agent_id")
    memory_tier_profile = value.get("memory_tier_profile")
    for label, field in (
        ("run_id", run_id),
        ("user_id", user_id),
        ("agent_id", agent_id),
        ("memory_tier_profile", memory_tier_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"mem0 portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("mem0 portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("mem0 portable summary summary.gate_verdict must be pass or fail")
    staleness_ceiling = summary.get("staleness_ceiling")
    if isinstance(staleness_ceiling, float):
        if not staleness_ceiling.is_integer() or staleness_ceiling < 0:
            raise InputError(
                "mem0 portable summary summary.staleness_ceiling must be a non-negative int"
            )
        staleness_ceiling = int(staleness_ceiling)
    if type(staleness_ceiling) is not int or staleness_ceiling < 0:
        raise InputError("mem0 portable summary summary.staleness_ceiling must be a non-negative int")
    for key in ("memory_slot_count", "slots_passed", "fact_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"mem0 portable summary summary.{key} must be a non-negative int")
    memory_slot_count = summary["memory_slot_count"]
    slots_passed = summary["slots_passed"]
    shortfall_count = summary["fact_shortfall_count"]
    raw_rows = value.get("memory_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("mem0 portable summary memory_results must be a non-empty array")
    if len(raw_rows) != memory_slot_count:
        raise InputError(
            "mem0 portable summary memory_results length must match summary.memory_slot_count"
        )
    slots: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"mem0 portable summary memory_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        memory_key = row.get("memory_key")
        facts_required = row.get("facts_required")
        facts_stored = row.get("facts_stored")
        recall_hits_budget = row.get("recall_hits_budget")
        recall_hits_observed = row.get("recall_hits_observed")
        staleness_hours = row.get("staleness_hours")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(memory_key, str) or not memory_key.strip():
            raise InputError(f"{where} memory_key must be a non-empty string")
        if memory_key in seen:
            raise InputError(f"duplicate memory_key {memory_key!r}")
        seen.add(memory_key)
        if type(facts_required) is not int or facts_required < 1:
            raise InputError(f"{where} facts_required must be a positive int")
        if type(facts_stored) is not int or facts_stored < 0:
            raise InputError(f"{where} facts_stored must be a non-negative int")
        if type(recall_hits_budget) is not int or recall_hits_budget < 1:
            raise InputError(f"{where} recall_hits_budget must be a positive int")
        if type(recall_hits_observed) is not int or recall_hits_observed < 0:
            raise InputError(f"{where} recall_hits_observed must be a non-negative int")
        if isinstance(staleness_hours, float):
            if not staleness_hours.is_integer() or staleness_hours < 0:
                raise InputError(f"{where} staleness_hours must be a non-negative int")
            staleness_hours = int(staleness_hours)
        if type(staleness_hours) is not int or staleness_hours < 0:
            raise InputError(f"{where} staleness_hours must be a non-negative int")
        if facts_stored > facts_required:
            raise InputError(f"{where} facts_stored cannot exceed facts_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            facts_stored == facts_required
            and recall_hits_observed <= recall_hits_budget
            and staleness_hours <= staleness_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match mem0 memory slot contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed slots must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "fact_shortfall" and facts_stored >= facts_required:
                raise InputError(f"{where} fact_shortfall requires stored below required")
            if gap_verdict == "recall_overrun" and recall_hits_observed <= recall_hits_budget:
                raise InputError(f"{where} recall_overrun requires observed above budget")
            if gap_verdict == "staleness_ceiling" and staleness_hours <= staleness_ceiling:
                raise InputError(f"{where} staleness_ceiling requires staleness above ceiling")
        entry: dict[str, Any] = {
            "memory_key": memory_key.strip(),
            "facts_required": facts_required,
            "facts_stored": facts_stored,
            "recall_hits_budget": recall_hits_budget,
            "recall_hits_observed": recall_hits_observed,
            "staleness_hours": staleness_hours,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        slots.append(entry)
    if passed_seen != slots_passed:
        raise InputError("mem0 portable summary slots_passed must match passed memory rows")
    expected_shortfall = memory_slot_count - slots_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "mem0 portable summary fact_shortfall_count must equal failed memory slots"
        )
    should_fail = slots_passed != memory_slot_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "mem0 portable summary gate_verdict pass requires every memory slot covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("mem0 portable summary gate_verdict fail requires memory slot gaps")
    return {
        "run_id": run_id.strip(),
        "user_id": user_id.strip(),
        "agent_id": agent_id.strip(),
        "memory_tier_profile": memory_tier_profile.strip(),
        "mem0_schema": _MEM0_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "staleness_ceiling": staleness_ceiling,
            "memory_slot_count": memory_slot_count,
            "slots_passed": slots_passed,
            "fact_shortfall_count": shortfall_count,
        },
        "memory_results": slots,
    }


def relai_audit_from_mem0_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_mem0_portable_summary(report)
    findings: list[dict[str, Any]] = []
    staleness_ceiling = validated["summary"]["staleness_ceiling"]
    for row in validated["memory_results"]:
        if row["passed"]:
            continue
        key = row["memory_key"]
        findings.append({
            "id": f"mem0_{key}"[:80],
            "kind": "risk",
            "pattern": f"mem0:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable mem0.memory_rollup/v1 from mem0ai/mem0 agent long-term memory; "
                "no live mem0 API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "mem0_memory_gap",
                "redacted_text": (
                    f"user={validated['user_id'][:24]}; "
                    f"agent={validated['agent_id'][:24]}; "
                    f"tier={validated['memory_tier_profile'][:24]}; "
                    f"facts={row['facts_stored']}/{row['facts_required']}; "
                    f"recall_hits={row['recall_hits_observed']}/{row['recall_hits_budget']}; "
                    f"staleness_h={row['staleness_hours']}/{staleness_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.mem0-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"mem0 portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.mem0-discover-import",
        "benchmark_id": (
            f"mem0:{validated['user_id']}:{validated['agent_id']}:"
            f"{validated['memory_tier_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest mem0 per-memory-slot retention coverage before ship; "
            "each slot needs full fact storage, recall hits within budget, and staleness at ceiling — "
            "not Milvus partition segments, Weaviate class shards, or LanceDB table fragments."
        ),
        "findings": findings,
    }