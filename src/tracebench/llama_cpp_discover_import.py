"""Import portable llama.cpp inference slot rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LLAMA_CPP_SCHEMA = "llama_cpp.slot_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "ctx_overrun",
    "batch_shortfall",
    "thermal_ceiling",
    "inconclusive",
})


def load_llama_cpp_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("llama_cpp portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("llama_cpp portable summary schema_version must be 1")
    report_schema = value.get("llama_cpp_schema", _LLAMA_CPP_SCHEMA)
    if report_schema != _LLAMA_CPP_SCHEMA:
        raise InputError(
            f"llama_cpp portable summary llama_cpp_schema must be {_LLAMA_CPP_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    runtime_id = value.get("runtime_id")
    model_gguf = value.get("model_gguf")
    quant_profile = value.get("quant_profile")
    for label, field in (
        ("run_id", run_id),
        ("runtime_id", runtime_id),
        ("model_gguf", model_gguf),
        ("quant_profile", quant_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"llama_cpp portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("llama_cpp portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("llama_cpp portable summary summary.gate_verdict must be pass or fail")
    thermal_ceiling_milli_c = summary.get("thermal_ceiling_milli_c")
    if type(thermal_ceiling_milli_c) is not int or thermal_ceiling_milli_c < 1:
        raise InputError(
            "llama_cpp portable summary summary.thermal_ceiling_milli_c must be a positive int"
        )
    for key in ("slot_count", "slots_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"llama_cpp portable summary summary.{key} must be a non-negative int")
    slot_count = summary["slot_count"]
    slots_passed = summary["slots_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("slot_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("llama_cpp portable summary slot_results must be a non-empty array")
    if len(raw_rows) != slot_count:
        raise InputError(
            "llama_cpp portable summary slot_results length must match summary.slot_count"
        )
    slots: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"llama_cpp portable summary slot_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        slot_key = row.get("slot_key")
        ctx_tokens_budget = row.get("ctx_tokens_budget")
        ctx_tokens_used = row.get("ctx_tokens_used")
        batch_slots = row.get("batch_slots")
        batch_filled = row.get("batch_filled")
        thermal_peak_milli_c = row.get("thermal_peak_milli_c")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(slot_key, str) or not slot_key.strip():
            raise InputError(f"{where} slot_key must be a non-empty string")
        if slot_key in seen:
            raise InputError(f"duplicate slot_key {slot_key!r}")
        seen.add(slot_key)
        if type(ctx_tokens_budget) is not int or ctx_tokens_budget < 1:
            raise InputError(f"{where} ctx_tokens_budget must be a positive int")
        if type(ctx_tokens_used) is not int or ctx_tokens_used < 0:
            raise InputError(f"{where} ctx_tokens_used must be a non-negative int")
        if type(batch_slots) is not int or batch_slots < 1:
            raise InputError(f"{where} batch_slots must be a positive int")
        if type(batch_filled) is not int or batch_filled < 0:
            raise InputError(f"{where} batch_filled must be a non-negative int")
        if type(thermal_peak_milli_c) is not int or thermal_peak_milli_c < 0:
            raise InputError(f"{where} thermal_peak_milli_c must be a non-negative int")
        if batch_filled > batch_slots:
            raise InputError(f"{where} batch_filled cannot exceed batch_slots")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            ctx_tokens_used <= ctx_tokens_budget
            and batch_filled == batch_slots
            and thermal_peak_milli_c <= thermal_ceiling_milli_c
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match llama.cpp inference slot contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed slots must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "ctx_overrun" and ctx_tokens_used <= ctx_tokens_budget:
                raise InputError(f"{where} ctx_overrun requires ctx_tokens_used above budget")
            if gap_verdict == "batch_shortfall" and batch_filled >= batch_slots:
                raise InputError(f"{where} batch_shortfall requires batch_filled below batch_slots")
            if gap_verdict == "thermal_ceiling" and thermal_peak_milli_c <= thermal_ceiling_milli_c:
                raise InputError(
                    f"{where} thermal_ceiling requires thermal_peak_milli_c above ceiling"
                )
        entry: dict[str, Any] = {
            "slot_key": slot_key.strip(),
            "ctx_tokens_budget": ctx_tokens_budget,
            "ctx_tokens_used": ctx_tokens_used,
            "batch_slots": batch_slots,
            "batch_filled": batch_filled,
            "thermal_peak_milli_c": thermal_peak_milli_c,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        slots.append(entry)
    if passed_seen != slots_passed:
        raise InputError("llama_cpp portable summary slots_passed must match passed slot rows")
    expected_shortfall = slot_count - slots_passed
    if shortfall_count != expected_shortfall:
        raise InputError("llama_cpp portable summary coverage_shortfall_count must equal failed slots")
    should_fail = slots_passed != slot_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "llama_cpp portable summary gate_verdict pass requires every inference slot covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("llama_cpp portable summary gate_verdict fail requires slot gaps")
    return {
        "run_id": run_id.strip(),
        "runtime_id": runtime_id.strip(),
        "model_gguf": model_gguf.strip(),
        "quant_profile": quant_profile.strip(),
        "llama_cpp_schema": _LLAMA_CPP_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "thermal_ceiling_milli_c": thermal_ceiling_milli_c,
            "slot_count": slot_count,
            "slots_passed": slots_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "slot_results": slots,
    }


def relai_audit_from_llama_cpp_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_llama_cpp_portable_summary(report)
    findings: list[dict[str, Any]] = []
    thermal_ceiling = validated["summary"]["thermal_ceiling_milli_c"]
    for row in validated["slot_results"]:
        if row["passed"]:
            continue
        key = row["slot_key"]
        findings.append({
            "id": f"llama_cpp_{key}"[:80],
            "kind": "risk",
            "pattern": f"llama_cpp:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable llama_cpp.slot_rollup/v1 from ggml-org/llama.cpp edge/local GGUF inference; "
                "no live llama.cpp server traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "llama_cpp_slot_gap",
                "redacted_text": (
                    f"runtime={validated['runtime_id'][:24]}; "
                    f"gguf={validated['model_gguf'][:24]}; "
                    f"quant={validated['quant_profile'][:24]}; "
                    f"ctx={row['ctx_tokens_used']}/{row['ctx_tokens_budget']}; "
                    f"batch={row['batch_filled']}/{row['batch_slots']}; "
                    f"thermal={row['thermal_peak_milli_c']}/{thermal_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.llama-cpp-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"llama_cpp portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.llama-cpp-discover-import",
        "benchmark_id": (
            f"llama_cpp:{validated['runtime_id']}:{validated['model_gguf']}:"
            f"{validated['quant_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest llama.cpp per-inference-slot coverage before ship; "
            "each slot needs ctx within budget, full batch fill, and thermal within ceiling — "
            "not Firecrawl crawl pages or vLLM PagedAttention scheduler rows."
        ),
        "findings": findings,
    }