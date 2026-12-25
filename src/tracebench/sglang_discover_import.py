"""Import portable SGLang serving batch rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SGLANG_SCHEMA = "sglang.batch_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "batch_shortfall",
    "token_overrun",
    "latency_ceiling",
    "inconclusive",
})


def load_sglang_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("sglang portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("sglang portable summary schema_version must be 1")
    report_schema = value.get("sglang_schema", _SGLANG_SCHEMA)
    if report_schema != _SGLANG_SCHEMA:
        raise InputError(f"sglang portable summary sglang_schema must be {_SGLANG_SCHEMA!r}")
    run_id = value.get("run_id")
    cluster_id = value.get("cluster_id")
    model_id = value.get("model_id")
    schedule_profile = value.get("schedule_profile")
    for label, field in (
        ("run_id", run_id),
        ("cluster_id", cluster_id),
        ("model_id", model_id),
        ("schedule_profile", schedule_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"sglang portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("sglang portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("sglang portable summary summary.gate_verdict must be pass or fail")
    max_latency_ms = summary.get("max_latency_ms", 120)
    if type(max_latency_ms) is not int or max_latency_ms < 1:
        raise InputError("sglang portable summary summary.max_latency_ms must be a positive int")
    for key in ("batch_count", "batches_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"sglang portable summary summary.{key} must be a non-negative int")
    batch_count = summary["batch_count"]
    batches_passed = summary["batches_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("batch_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("sglang portable summary batch_results must be a non-empty array")
    if len(raw_rows) != batch_count:
        raise InputError(
            "sglang portable summary batch_results length must match summary.batch_count"
        )
    batches: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"sglang portable summary batch_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        batch_key = row.get("batch_key")
        requests_planned = row.get("requests_planned")
        requests_completed = row.get("requests_completed")
        tokens_budget = row.get("tokens_budget")
        tokens_used = row.get("tokens_used")
        latency_ms = row.get("latency_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(batch_key, str) or not batch_key.strip():
            raise InputError(f"{where} batch_key must be a non-empty string")
        if batch_key in seen:
            raise InputError(f"duplicate batch_key {batch_key!r}")
        seen.add(batch_key)
        if type(requests_planned) is not int or requests_planned < 1:
            raise InputError(f"{where} requests_planned must be a positive int")
        if type(requests_completed) is not int or requests_completed < 0:
            raise InputError(f"{where} requests_completed must be a non-negative int")
        if type(tokens_budget) is not int or tokens_budget < 1:
            raise InputError(f"{where} tokens_budget must be a positive int")
        if type(tokens_used) is not int or tokens_used < 0:
            raise InputError(f"{where} tokens_used must be a non-negative int")
        if type(latency_ms) is not int or latency_ms < 0:
            raise InputError(f"{where} latency_ms must be a non-negative int")
        if requests_completed > requests_planned:
            raise InputError(f"{where} requests_completed cannot exceed requests_planned")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            requests_completed == requests_planned
            and tokens_used <= tokens_budget
            and latency_ms <= max_latency_ms
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match sglang serving batch contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed batches must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "batch_shortfall" and requests_completed >= requests_planned:
                raise InputError(f"{where} batch_shortfall requires completed < planned")
            if gap_verdict == "token_overrun" and tokens_used <= tokens_budget:
                raise InputError(f"{where} token_overrun requires tokens_used above tokens_budget")
            if gap_verdict == "latency_ceiling" and latency_ms <= max_latency_ms:
                raise InputError(
                    f"{where} latency_ceiling requires latency_ms above max_latency_ms"
                )
        entry: dict[str, Any] = {
            "batch_key": batch_key.strip(),
            "requests_planned": requests_planned,
            "requests_completed": requests_completed,
            "tokens_budget": tokens_budget,
            "tokens_used": tokens_used,
            "latency_ms": latency_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        batches.append(entry)
    if passed_seen != batches_passed:
        raise InputError("sglang portable summary batches_passed must match passed batch rows")
    expected_shortfall = batch_count - batches_passed
    if shortfall_count != expected_shortfall:
        raise InputError("sglang portable summary coverage_shortfall_count must equal failed batches")
    should_fail = batches_passed != batch_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("sglang portable summary gate_verdict pass requires every batch covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("sglang portable summary gate_verdict fail requires batch gaps")
    return {
        "run_id": run_id.strip(),
        "cluster_id": cluster_id.strip(),
        "model_id": model_id.strip(),
        "schedule_profile": schedule_profile.strip(),
        "sglang_schema": _SGLANG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_latency_ms": max_latency_ms,
            "batch_count": batch_count,
            "batches_passed": batches_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "batch_results": batches,
    }


def relai_audit_from_sglang_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_sglang_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_latency = validated["summary"]["max_latency_ms"]
    for row in validated["batch_results"]:
        if row["passed"]:
            continue
        key = row["batch_key"]
        findings.append({
            "id": f"sglang_{key}"[:80],
            "kind": "risk",
            "pattern": f"sglang:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable sglang.batch_rollup/v1 from SGLang RadixAttention serving distill; "
                "no live SGLang cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "sglang_batch_gap",
                "redacted_text": (
                    f"cluster={validated['cluster_id']}; model={validated['model_id']}; "
                    f"profile={validated['schedule_profile'][:24]}; "
                    f"reqs={row['requests_completed']}/{row['requests_planned']}; "
                    f"tokens={row['tokens_used']}/{row['tokens_budget']}; "
                    f"latency_ms={row['latency_ms']}/{max_latency}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.sglang-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"sglang portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.sglang-discover-import",
        "benchmark_id": (
            f"sglang:{validated['cluster_id']}:{validated['model_id']}:"
            f"{validated['schedule_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest SGLang per-serving-batch coverage before ship; "
            "each batch needs full request completion, token budget, and latency ceiling — "
            "not Marvin orchestration subtasks, BAML function schema rows, or crew delegation steps."
        ),
        "findings": findings,
    }