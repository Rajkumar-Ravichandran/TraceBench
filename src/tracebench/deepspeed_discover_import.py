"""Import portable DeepSpeed ZeRO shard rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_DEEPSPEED_SCHEMA = "deepspeed.zero_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "shard_shortfall",
    "comm_overrun",
    "overflow_ceiling",
    "inconclusive",
})


def load_deepspeed_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("deepspeed portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("deepspeed portable summary schema_version must be 1")
    report_schema = value.get("deepspeed_schema", _DEEPSPEED_SCHEMA)
    if report_schema != _DEEPSPEED_SCHEMA:
        raise InputError(
            f"deepspeed portable summary deepspeed_schema must be {_DEEPSPEED_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    job_id = value.get("job_id")
    model_id = value.get("model_id")
    zero_stage_profile = value.get("zero_stage_profile")
    for label, field in (
        ("run_id", run_id),
        ("job_id", job_id),
        ("model_id", model_id),
        ("zero_stage_profile", zero_stage_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"deepspeed portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("deepspeed portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("deepspeed portable summary summary.gate_verdict must be pass or fail")
    max_grad_overflow_hits = summary.get("max_grad_overflow_hits", 0)
    if type(max_grad_overflow_hits) is not int or max_grad_overflow_hits < 0:
        raise InputError(
            "deepspeed portable summary summary.max_grad_overflow_hits must be a non-negative int"
        )
    for key in ("shard_count", "shards_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"deepspeed portable summary summary.{key} must be a non-negative int")
    shard_count = summary["shard_count"]
    shards_passed = summary["shards_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("shard_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("deepspeed portable summary shard_results must be a non-empty array")
    if len(raw_rows) != shard_count:
        raise InputError(
            "deepspeed portable summary shard_results length must match summary.shard_count"
        )
    shards: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"deepspeed portable summary shard_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        shard_key = row.get("shard_key")
        params_required = row.get("params_required")
        params_sharded = row.get("params_sharded")
        grad_overflow_hits = row.get("grad_overflow_hits")
        comm_bytes_budget = row.get("comm_bytes_budget")
        comm_bytes_used = row.get("comm_bytes_used")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(shard_key, str) or not shard_key.strip():
            raise InputError(f"{where} shard_key must be a non-empty string")
        if shard_key in seen:
            raise InputError(f"duplicate shard_key {shard_key!r}")
        seen.add(shard_key)
        if type(params_required) is not int or params_required < 1:
            raise InputError(f"{where} params_required must be a positive int")
        if type(params_sharded) is not int or params_sharded < 0:
            raise InputError(f"{where} params_sharded must be a non-negative int")
        if type(grad_overflow_hits) is not int or grad_overflow_hits < 0:
            raise InputError(f"{where} grad_overflow_hits must be a non-negative int")
        if type(comm_bytes_budget) is not int or comm_bytes_budget < 1:
            raise InputError(f"{where} comm_bytes_budget must be a positive int")
        if type(comm_bytes_used) is not int or comm_bytes_used < 0:
            raise InputError(f"{where} comm_bytes_used must be a non-negative int")
        if params_sharded > params_required:
            raise InputError(f"{where} params_sharded cannot exceed params_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            params_sharded == params_required
            and comm_bytes_used <= comm_bytes_budget
            and grad_overflow_hits <= max_grad_overflow_hits
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match deepspeed ZeRO shard contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed shards must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "shard_shortfall" and params_sharded >= params_required:
                raise InputError(f"{where} shard_shortfall requires sharded < required")
            if gap_verdict == "comm_overrun" and comm_bytes_used <= comm_bytes_budget:
                raise InputError(f"{where} comm_overrun requires comm_bytes_used above budget")
            if gap_verdict == "overflow_ceiling" and grad_overflow_hits <= max_grad_overflow_hits:
                raise InputError(
                    f"{where} overflow_ceiling requires grad_overflow_hits above max"
                )
        entry: dict[str, Any] = {
            "shard_key": shard_key.strip(),
            "params_required": params_required,
            "params_sharded": params_sharded,
            "grad_overflow_hits": grad_overflow_hits,
            "comm_bytes_budget": comm_bytes_budget,
            "comm_bytes_used": comm_bytes_used,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        shards.append(entry)
    if passed_seen != shards_passed:
        raise InputError("deepspeed portable summary shards_passed must match passed shard rows")
    expected_shortfall = shard_count - shards_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "deepspeed portable summary coverage_shortfall_count must equal failed shards"
        )
    should_fail = shards_passed != shard_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "deepspeed portable summary gate_verdict pass requires every ZeRO shard covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("deepspeed portable summary gate_verdict fail requires shard gaps")
    return {
        "run_id": run_id.strip(),
        "job_id": job_id.strip(),
        "model_id": model_id.strip(),
        "zero_stage_profile": zero_stage_profile.strip(),
        "deepspeed_schema": _DEEPSPEED_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_grad_overflow_hits": max_grad_overflow_hits,
            "shard_count": shard_count,
            "shards_passed": shards_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "shard_results": shards,
    }


def relai_audit_from_deepspeed_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_deepspeed_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_overflow = validated["summary"]["max_grad_overflow_hits"]
    for row in validated["shard_results"]:
        if row["passed"]:
            continue
        key = row["shard_key"]
        findings.append({
            "id": f"deepspeed_{key}"[:80],
            "kind": "risk",
            "pattern": f"deepspeed:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable deepspeed.zero_rollup/v1 from Microsoft DeepSpeed ZeRO distributed training; "
                "no live DeepSpeed training traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "deepspeed_zero_shard_gap",
                "redacted_text": (
                    f"job={validated['job_id']}; model={validated['model_id']}; "
                    f"profile={validated['zero_stage_profile'][:24]}; "
                    f"params={row['params_sharded']}/{row['params_required']}; "
                    f"comm_bytes={row['comm_bytes_used']}/{row['comm_bytes_budget']}; "
                    f"overflow_hits={row['grad_overflow_hits']}/{max_overflow}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.deepspeed-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"deepspeed portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.deepspeed-discover-import",
        "benchmark_id": (
            f"deepspeed:{validated['job_id']}:{validated['model_id']}:"
            f"{validated['zero_stage_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest DeepSpeed per-ZeRO-shard coverage before ship; "
            "each shard needs full parameter sharding, comm bytes budget, and grad overflow ceiling — "
            "not TensorRT-LLM engine builds, Haystack RAG components, or LMDeploy pipeline stages."
        ),
        "findings": findings,
    }