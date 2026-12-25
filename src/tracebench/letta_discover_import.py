"""Import portable Letta core-memory block rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LETTA_SCHEMA = "letta.agent_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "block_shortfall",
    "tool_overrun",
    "context_ceiling",
    "inconclusive",
})


def load_letta_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("letta portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("letta portable summary schema_version must be 1")
    report_schema = value.get("letta_schema", _LETTA_SCHEMA)
    if report_schema != _LETTA_SCHEMA:
        raise InputError(f"letta portable summary letta_schema must be {_LETTA_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_id = value.get("agent_id")
    persona_profile = value.get("persona_profile")
    core_memory_profile = value.get("core_memory_profile")
    for label, field in (
        ("run_id", run_id),
        ("agent_id", agent_id),
        ("persona_profile", persona_profile),
        ("core_memory_profile", core_memory_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"letta portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("letta portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("letta portable summary summary.gate_verdict must be pass or fail")
    context_ceiling = summary.get("context_ceiling")
    if isinstance(context_ceiling, float):
        if not context_ceiling.is_integer() or context_ceiling < 0:
            raise InputError(
                "letta portable summary summary.context_ceiling must be a non-negative int"
            )
        context_ceiling = int(context_ceiling)
    if type(context_ceiling) is not int or context_ceiling < 0:
        raise InputError(
            "letta portable summary summary.context_ceiling must be a non-negative int"
        )
    for key in ("block_count", "blocks_passed", "block_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"letta portable summary summary.{key} must be a non-negative int")
    block_count = summary["block_count"]
    blocks_passed = summary["blocks_passed"]
    shortfall_count = summary["block_shortfall_count"]
    raw_rows = value.get("block_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("letta portable summary block_results must be a non-empty array")
    if len(raw_rows) != block_count:
        raise InputError(
            "letta portable summary block_results length must match summary.block_count"
        )
    blocks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"letta portable summary block_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        block_key = row.get("block_key")
        blocks_required = row.get("blocks_required")
        blocks_active = row.get("blocks_active")
        tool_budget = row.get("tool_budget")
        tool_used = row.get("tool_used")
        context_tokens = row.get("context_tokens")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(block_key, str) or not block_key.strip():
            raise InputError(f"{where} block_key must be a non-empty string")
        if block_key in seen:
            raise InputError(f"duplicate block_key {block_key!r}")
        seen.add(block_key)
        if type(blocks_required) is not int or blocks_required < 1:
            raise InputError(f"{where} blocks_required must be a positive int")
        if type(blocks_active) is not int or blocks_active < 0:
            raise InputError(f"{where} blocks_active must be a non-negative int")
        if type(tool_budget) is not int or tool_budget < 1:
            raise InputError(f"{where} tool_budget must be a positive int")
        if type(tool_used) is not int or tool_used < 0:
            raise InputError(f"{where} tool_used must be a non-negative int")
        if isinstance(context_tokens, float):
            if not context_tokens.is_integer() or context_tokens < 0:
                raise InputError(f"{where} context_tokens must be a non-negative int")
            context_tokens = int(context_tokens)
        if type(context_tokens) is not int or context_tokens < 0:
            raise InputError(f"{where} context_tokens must be a non-negative int")
        if blocks_active > blocks_required:
            raise InputError(f"{where} blocks_active cannot exceed blocks_required")
        if tool_used > tool_budget and blocks_active < blocks_required:
            pass  # gap verdict disambiguates
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            blocks_active == blocks_required
            and tool_used <= tool_budget
            and context_tokens <= context_ceiling
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match Letta core-memory block contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed blocks must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "block_shortfall" and blocks_active >= blocks_required:
                raise InputError(f"{where} block_shortfall requires active below required")
            if gap_verdict == "tool_overrun" and tool_used <= tool_budget:
                raise InputError(f"{where} tool_overrun requires tool_used above budget")
            if gap_verdict == "context_ceiling" and context_tokens <= context_ceiling:
                raise InputError(f"{where} context_ceiling requires tokens above ceiling")
        entry: dict[str, Any] = {
            "block_key": block_key.strip(),
            "blocks_required": blocks_required,
            "blocks_active": blocks_active,
            "tool_budget": tool_budget,
            "tool_used": tool_used,
            "context_tokens": context_tokens,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        blocks.append(entry)
    if passed_seen != blocks_passed:
        raise InputError("letta portable summary blocks_passed must match passed block rows")
    expected_shortfall = block_count - blocks_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "letta portable summary block_shortfall_count must equal failed block rows"
        )
    should_fail = blocks_passed != block_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "letta portable summary gate_verdict pass requires every core memory block covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("letta portable summary gate_verdict fail requires core memory gaps")
    return {
        "run_id": run_id.strip(),
        "agent_id": agent_id.strip(),
        "persona_profile": persona_profile.strip(),
        "core_memory_profile": core_memory_profile.strip(),
        "letta_schema": _LETTA_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "context_ceiling": context_ceiling,
            "block_count": block_count,
            "blocks_passed": blocks_passed,
            "block_shortfall_count": shortfall_count,
        },
        "block_results": blocks,
    }


def relai_audit_from_letta_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_letta_portable_summary(report)
    findings: list[dict[str, Any]] = []
    ceiling = validated["summary"]["context_ceiling"]
    for row in validated["block_results"]:
        if row["passed"]:
            continue
        key = row["block_key"]
        findings.append({
            "id": f"letta_{key}"[:80],
            "kind": "risk",
            "pattern": f"letta:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable letta.agent_rollup/v1 from letta-ai/letta MemGPT-style core memory; "
                "no live Letta API traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "letta_block_gap",
                "redacted_text": (
                    f"agent={validated['agent_id'][:24]}; "
                    f"persona={validated['persona_profile'][:24]}; "
                    f"core={validated['core_memory_profile'][:24]}; "
                    f"blocks={row['blocks_active']}/{row['blocks_required']}; "
                    f"tools={row['tool_used']}/{row['tool_budget']}; "
                    f"ctx={row['context_tokens']}/{ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.letta-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"letta portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.letta-discover-import",
        "benchmark_id": (
            f"letta:{validated['agent_id']}:{validated['persona_profile']}:"
            f"{validated['core_memory_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Letta per-core-memory-block coverage before ship; "
            "each block needs full active slots, tool calls within budget, and context tokens "
            "at ceiling — not Zep session episodes or mem0 memory slots."
        ),
        "findings": findings,
    }