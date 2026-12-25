"""Import portable vLLM scheduler slot rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_VLLM_SCHEMA = "vllm.scheduler_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "admission_shortfall",
    "kv_spike",
    "decode_ceiling",
    "inconclusive",
})


def load_vllm_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("vllm portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("vllm portable summary schema_version must be 1")
    report_schema = value.get("vllm_schema", _VLLM_SCHEMA)
    if report_schema != _VLLM_SCHEMA:
        raise InputError(f"vllm portable summary vllm_schema must be {_VLLM_SCHEMA!r}")
    run_id = value.get("run_id")
    engine_id = value.get("engine_id")
    model_id = value.get("model_id")
    kv_profile = value.get("kv_profile")
    for label, field in (
        ("run_id", run_id),
        ("engine_id", engine_id),
        ("model_id", model_id),
        ("kv_profile", kv_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"vllm portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("vllm portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("vllm portable summary summary.gate_verdict must be pass or fail")
    kv_token_budget = summary.get("kv_token_budget")
    max_decode_tokens = summary.get("max_decode_tokens_per_slot")
    if type(kv_token_budget) is not int or kv_token_budget < 1:
        raise InputError("vllm portable summary summary.kv_token_budget must be a positive int")
    if type(max_decode_tokens) is not int or max_decode_tokens < 1:
        raise InputError(
            "vllm portable summary summary.max_decode_tokens_per_slot must be a positive int"
        )
    for key in ("slot_count", "slots_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"vllm portable summary summary.{key} must be a non-negative int")
    slot_count = summary["slot_count"]
    slots_passed = summary["slots_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("slot_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("vllm portable summary slot_results must be a non-empty array")
    if len(raw_rows) != slot_count:
        raise InputError(
            "vllm portable summary slot_results length must match summary.slot_count"
        )
    slots: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"vllm portable summary slot_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        slot_key = row.get("slot_key")
        sequences_admitted = row.get("sequences_admitted")
        sequences_completed = row.get("sequences_completed")
        prefill_tokens = row.get("prefill_tokens")
        decode_tokens = row.get("decode_tokens")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(slot_key, str) or not slot_key.strip():
            raise InputError(f"{where} slot_key must be a non-empty string")
        if slot_key in seen:
            raise InputError(f"duplicate slot_key {slot_key!r}")
        seen.add(slot_key)
        if type(sequences_admitted) is not int or sequences_admitted < 1:
            raise InputError(f"{where} sequences_admitted must be a positive int")
        if type(sequences_completed) is not int or sequences_completed < 0:
            raise InputError(f"{where} sequences_completed must be a non-negative int")
        if type(prefill_tokens) is not int or prefill_tokens < 0:
            raise InputError(f"{where} prefill_tokens must be a non-negative int")
        if type(decode_tokens) is not int or decode_tokens < 0:
            raise InputError(f"{where} decode_tokens must be a non-negative int")
        if sequences_completed > sequences_admitted:
            raise InputError(f"{where} sequences_completed cannot exceed sequences_admitted")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            sequences_completed == sequences_admitted
            and prefill_tokens <= kv_token_budget
            and decode_tokens <= max_decode_tokens
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match vllm scheduler slot contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed slots must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "admission_shortfall" and sequences_completed >= sequences_admitted:
                raise InputError(f"{where} admission_shortfall requires completed < admitted")
            if gap_verdict == "kv_spike" and prefill_tokens <= kv_token_budget:
                raise InputError(f"{where} kv_spike requires prefill_tokens above kv_token_budget")
            if gap_verdict == "decode_ceiling" and decode_tokens <= max_decode_tokens:
                raise InputError(f"{where} decode_ceiling requires decode_tokens above ceiling")
        entry: dict[str, Any] = {
            "slot_key": slot_key.strip(),
            "sequences_admitted": sequences_admitted,
            "sequences_completed": sequences_completed,
            "prefill_tokens": prefill_tokens,
            "decode_tokens": decode_tokens,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        slots.append(entry)
    if passed_seen != slots_passed:
        raise InputError("vllm portable summary slots_passed must match passed slot rows")
    expected_shortfall = slot_count - slots_passed
    if shortfall_count != expected_shortfall:
        raise InputError("vllm portable summary coverage_shortfall_count must equal failed slots")
    should_fail = slots_passed != slot_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("vllm portable summary gate_verdict pass requires every slot covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("vllm portable summary gate_verdict fail requires scheduler gaps")
    return {
        "run_id": run_id.strip(),
        "engine_id": engine_id.strip(),
        "model_id": model_id.strip(),
        "kv_profile": kv_profile.strip(),
        "vllm_schema": _VLLM_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "kv_token_budget": kv_token_budget,
            "max_decode_tokens_per_slot": max_decode_tokens,
            "slot_count": slot_count,
            "slots_passed": slots_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "slot_results": slots,
    }


def relai_audit_from_vllm_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_vllm_portable_summary(report)
    findings: list[dict[str, Any]] = []
    kv_budget = validated["summary"]["kv_token_budget"]
    decode_ceiling = validated["summary"]["max_decode_tokens_per_slot"]
    for row in validated["slot_results"]:
        if row["passed"]:
            continue
        key = row["slot_key"]
        findings.append({
            "id": f"vllm_{key}"[:80],
            "kind": "risk",
            "pattern": f"vllm:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable vllm.scheduler_rollup/v1 from vLLM PagedAttention serving distill; "
                "no live vLLM engine traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "vllm_scheduler_gap",
                "redacted_text": (
                    f"engine={validated['engine_id']}; model={validated['model_id']}; "
                    f"kv_profile={validated['kv_profile'][:24]}; "
                    f"seqs={row['sequences_completed']}/{row['sequences_admitted']}; "
                    f"prefill={row['prefill_tokens']}/{kv_budget}; "
                    f"decode={row['decode_tokens']}/{decode_ceiling}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.vllm-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"vllm portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.vllm-discover-import",
        "benchmark_id": (
            f"vllm:{validated['engine_id']}:{validated['model_id']}:"
            f"{validated['kv_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest vLLM per-scheduler-slot coverage before ship; "
            "each slot needs full sequence admission, PagedAttention KV budget, and decode ceiling — "
            "not SGLang serving-batch rows, Marvin orchestration tasks, or BAML function schema rows."
        ),
        "findings": findings,
    }