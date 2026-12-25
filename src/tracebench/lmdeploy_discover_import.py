"""Import portable LMDeploy inference pipeline rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LMDEPLOY_SCHEMA = "lmdeploy.pipeline_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "stage_shortfall",
    "slot_overrun",
    "latency_ceiling",
    "inconclusive",
})


def load_lmdeploy_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("lmdeploy portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("lmdeploy portable summary schema_version must be 1")
    report_schema = value.get("lmdeploy_schema", _LMDEPLOY_SCHEMA)
    if report_schema != _LMDEPLOY_SCHEMA:
        raise InputError(
            f"lmdeploy portable summary lmdeploy_schema must be {_LMDEPLOY_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    deployment_id = value.get("deployment_id")
    model_id = value.get("model_id")
    backend_profile = value.get("backend_profile")
    for label, field in (
        ("run_id", run_id),
        ("deployment_id", deployment_id),
        ("model_id", model_id),
        ("backend_profile", backend_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"lmdeploy portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("lmdeploy portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("lmdeploy portable summary summary.gate_verdict must be pass or fail")
    max_latency_ms = summary.get("max_latency_ms", 120)
    if type(max_latency_ms) is not int or max_latency_ms < 1:
        raise InputError("lmdeploy portable summary summary.max_latency_ms must be a positive int")
    for key in ("stage_count", "stages_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"lmdeploy portable summary summary.{key} must be a non-negative int")
    stage_count = summary["stage_count"]
    stages_passed = summary["stages_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("stage_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("lmdeploy portable summary stage_results must be a non-empty array")
    if len(raw_rows) != stage_count:
        raise InputError(
            "lmdeploy portable summary stage_results length must match summary.stage_count"
        )
    stages: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"lmdeploy portable summary stage_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        stage_key = row.get("stage_key")
        stages_required = row.get("stages_required")
        stages_completed = row.get("stages_completed")
        batch_slots = row.get("batch_slots")
        slots_used = row.get("slots_used")
        latency_ms = row.get("latency_ms")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(stage_key, str) or not stage_key.strip():
            raise InputError(f"{where} stage_key must be a non-empty string")
        if stage_key in seen:
            raise InputError(f"duplicate stage_key {stage_key!r}")
        seen.add(stage_key)
        if type(stages_required) is not int or stages_required < 1:
            raise InputError(f"{where} stages_required must be a positive int")
        if type(stages_completed) is not int or stages_completed < 0:
            raise InputError(f"{where} stages_completed must be a non-negative int")
        if type(batch_slots) is not int or batch_slots < 1:
            raise InputError(f"{where} batch_slots must be a positive int")
        if type(slots_used) is not int or slots_used < 0:
            raise InputError(f"{where} slots_used must be a non-negative int")
        if type(latency_ms) is not int or latency_ms < 0:
            raise InputError(f"{where} latency_ms must be a non-negative int")
        if stages_completed > stages_required:
            raise InputError(f"{where} stages_completed cannot exceed stages_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            stages_completed == stages_required
            and slots_used <= batch_slots
            and latency_ms <= max_latency_ms
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match lmdeploy inference pipeline contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed stages must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "stage_shortfall" and stages_completed >= stages_required:
                raise InputError(f"{where} stage_shortfall requires completed < required")
            if gap_verdict == "slot_overrun" and slots_used <= batch_slots:
                raise InputError(f"{where} slot_overrun requires slots_used above batch_slots")
            if gap_verdict == "latency_ceiling" and latency_ms <= max_latency_ms:
                raise InputError(
                    f"{where} latency_ceiling requires latency_ms above max_latency_ms"
                )
        entry: dict[str, Any] = {
            "stage_key": stage_key.strip(),
            "stages_required": stages_required,
            "stages_completed": stages_completed,
            "batch_slots": batch_slots,
            "slots_used": slots_used,
            "latency_ms": latency_ms,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        stages.append(entry)
    if passed_seen != stages_passed:
        raise InputError("lmdeploy portable summary stages_passed must match passed stage rows")
    expected_shortfall = stage_count - stages_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "lmdeploy portable summary coverage_shortfall_count must equal failed stages"
        )
    should_fail = stages_passed != stage_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "lmdeploy portable summary gate_verdict pass requires every pipeline stage covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("lmdeploy portable summary gate_verdict fail requires pipeline gaps")
    return {
        "run_id": run_id.strip(),
        "deployment_id": deployment_id.strip(),
        "model_id": model_id.strip(),
        "backend_profile": backend_profile.strip(),
        "lmdeploy_schema": _LMDEPLOY_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_latency_ms": max_latency_ms,
            "stage_count": stage_count,
            "stages_passed": stages_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "stage_results": stages,
    }


def relai_audit_from_lmdeploy_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_lmdeploy_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_latency = validated["summary"]["max_latency_ms"]
    for row in validated["stage_results"]:
        if row["passed"]:
            continue
        key = row["stage_key"]
        findings.append({
            "id": f"lmdeploy_{key}"[:80],
            "kind": "risk",
            "pattern": f"lmdeploy:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable lmdeploy.pipeline_rollup/v1 from InternLM LMDeploy TurboMind distill; "
                "no live LMDeploy serving traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "lmdeploy_pipeline_gap",
                "redacted_text": (
                    f"deployment={validated['deployment_id']}; model={validated['model_id']}; "
                    f"profile={validated['backend_profile'][:24]}; "
                    f"stages={row['stages_completed']}/{row['stages_required']}; "
                    f"slots={row['slots_used']}/{row['batch_slots']}; "
                    f"latency_ms={row['latency_ms']}/{max_latency}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.lmdeploy-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"lmdeploy portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.lmdeploy-discover-import",
        "benchmark_id": (
            f"lmdeploy:{validated['deployment_id']}:{validated['model_id']}:"
            f"{validated['backend_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest LMDeploy per-inference-pipeline-stage coverage before ship; "
            "each stage needs full stage completion, TurboMind batch slot budget, and latency ceiling — "
            "not Guidance template steps, vLLM scheduler slots, or SGLang serving-batch rows."
        ),
        "findings": findings,
    }