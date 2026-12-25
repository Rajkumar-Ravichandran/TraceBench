"""Import portable Atomic Agents capability slot rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ATOMIC_AGENTS_SCHEMA = "atomic_agents.capability_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "slot_shortfall",
    "token_overrun_spike",
    "capability_ceiling",
    "inconclusive",
})


def load_atomic_agents_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("atomic agents portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("atomic agents portable summary schema_version must be 1")
    report_schema = value.get("atomic_agents_schema", _ATOMIC_AGENTS_SCHEMA)
    if report_schema != _ATOMIC_AGENTS_SCHEMA:
        raise InputError(
            f"atomic agents portable summary atomic_agents_schema must be {_ATOMIC_AGENTS_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    agent_id = value.get("agent_id")
    capability_profile = value.get("capability_profile")
    model_profile = value.get("model_profile")
    for label, field in (
        ("run_id", run_id),
        ("agent_id", agent_id),
        ("capability_profile", capability_profile),
        ("model_profile", model_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"atomic agents portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("atomic agents portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("atomic agents portable summary summary.gate_verdict must be pass or fail")
    prompt_tokens_ceiling = summary.get("prompt_tokens_ceiling")
    if type(prompt_tokens_ceiling) is not int or prompt_tokens_ceiling < 1:
        raise InputError(
            "atomic agents portable summary summary.prompt_tokens_ceiling must be a positive int"
        )
    for key in ("capability_count", "capabilities_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"atomic agents portable summary summary.{key} must be a non-negative int")
    capability_count = summary["capability_count"]
    capabilities_passed = summary["capabilities_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("capability_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("atomic agents portable summary capability_results must be a non-empty array")
    if len(raw_rows) != capability_count:
        raise InputError(
            "atomic agents portable summary capability_results length must match summary.capability_count"
        )
    capabilities: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"atomic agents portable summary capability_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        capability_key = row.get("capability_key")
        slots_budget = row.get("slots_budget")
        slots_bound = row.get("slots_bound")
        prompt_tokens_budget = row.get("prompt_tokens_budget")
        prompt_tokens_used = row.get("prompt_tokens_used")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(capability_key, str) or not capability_key.strip():
            raise InputError(f"{where} capability_key must be a non-empty string")
        if capability_key in seen:
            raise InputError(f"duplicate capability_key {capability_key!r}")
        seen.add(capability_key)
        if type(slots_budget) is not int or slots_budget < 1:
            raise InputError(f"{where} slots_budget must be a positive int")
        if type(slots_bound) is not int or slots_bound < 0:
            raise InputError(f"{where} slots_bound must be a non-negative int")
        if type(prompt_tokens_budget) is not int or prompt_tokens_budget < 1:
            raise InputError(f"{where} prompt_tokens_budget must be a positive int")
        if type(prompt_tokens_used) is not int or prompt_tokens_used < 0:
            raise InputError(f"{where} prompt_tokens_used must be a non-negative int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            slots_bound >= slots_budget
            and prompt_tokens_used >= prompt_tokens_budget
            and prompt_tokens_used <= prompt_tokens_ceiling
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Atomic Agents capability slot binding contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed capabilities must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "slot_shortfall" and slots_bound >= slots_budget:
                raise InputError(
                    f"{where} slot_shortfall requires slots_bound < slots_budget"
                )
            if gap_verdict == "token_overrun_spike":
                if slots_bound < slots_budget:
                    raise InputError(
                        f"{where} token_overrun_spike requires slots_bound >= slots_budget"
                    )
                if prompt_tokens_used >= prompt_tokens_budget:
                    raise InputError(
                        f"{where} token_overrun_spike requires prompt_tokens_used < prompt_tokens_budget"
                    )
            if gap_verdict == "capability_ceiling":
                if slots_bound < slots_budget:
                    raise InputError(
                        f"{where} capability_ceiling requires slots_bound >= slots_budget"
                    )
                if prompt_tokens_used < prompt_tokens_budget:
                    raise InputError(
                        f"{where} capability_ceiling requires prompt_tokens_used >= prompt_tokens_budget"
                    )
                if prompt_tokens_used <= prompt_tokens_ceiling:
                    raise InputError(
                        f"{where} capability_ceiling requires prompt_tokens_used above "
                        "prompt_tokens_ceiling"
                    )
        entry: dict[str, Any] = {
            "capability_key": capability_key.strip(),
            "slots_budget": slots_budget,
            "slots_bound": slots_bound,
            "prompt_tokens_budget": prompt_tokens_budget,
            "prompt_tokens_used": prompt_tokens_used,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        capabilities.append(entry)
    if passed_seen != capabilities_passed:
        raise InputError(
            "atomic agents portable summary capabilities_passed must match passed capability rows"
        )
    expected_shortfall = capability_count - capabilities_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "atomic agents portable summary coverage_shortfall_count must equal failed capabilities"
        )
    should_fail = capabilities_passed != capability_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "atomic agents portable summary gate_verdict pass requires every capability slot bound"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("atomic agents portable summary gate_verdict fail requires capability gaps")
    return {
        "run_id": run_id.strip(),
        "agent_id": agent_id.strip(),
        "capability_profile": capability_profile.strip(),
        "model_profile": model_profile.strip(),
        "atomic_agents_schema": _ATOMIC_AGENTS_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "prompt_tokens_ceiling": prompt_tokens_ceiling,
            "capability_count": capability_count,
            "capabilities_passed": capabilities_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "capability_results": capabilities,
    }


def relai_audit_from_atomic_agents_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_atomic_agents_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["prompt_tokens_ceiling"]
    for row in validated["capability_results"]:
        if row["passed"]:
            continue
        key = row["capability_key"]
        findings.append({
            "id": f"atomic_agents_{key}"[:80],
            "kind": "risk",
            "pattern": f"atomic_agents:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable atomic_agents.capability_rollup/v1 from BrainInc Atomic Agents "
                "composable capability distill; no live Atomic Agents cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "capability_slot_gap",
                "redacted_text": (
                    f"agent={validated['agent_id']}; "
                    f"cap_profile={validated['capability_profile'][:20]}; "
                    f"model={validated['model_profile']}; "
                    f"slots={row['slots_bound']}/{row['slots_budget']}; "
                    f"tokens={row['prompt_tokens_used']}/{row['prompt_tokens_budget']} "
                    f"ceil={ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.atomic-agents-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"atomic agents portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.atomic-agents-discover-import",
        "benchmark_id": (
            f"atomic_agents:{validated['agent_id']}:{validated['capability_profile']}:"
            f"{validated['model_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Atomic Agents per-capability-slot binding coverage before ship; "
            "each slot needs full slots_bound budget, prompt token budget, and capability "
            "token ceiling — not AgentScope pipeline stages."
        ),
        "findings": findings,
    }