"""Import portable Pathway streaming pipeline rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PATHWAY_SCHEMA = "pathway.pipeline_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "batch_shortfall",
    "lag_overrun",
    "backpressure_ceiling",
    "inconclusive",
})


def load_pathway_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("pathway portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("pathway portable summary schema_version must be 1")
    report_schema = value.get("pathway_schema", _PATHWAY_SCHEMA)
    if report_schema != _PATHWAY_SCHEMA:
        raise InputError(
            f"pathway portable summary pathway_schema must be {_PATHWAY_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    pipeline_id = value.get("pipeline_id")
    source_profile = value.get("source_profile")
    sync_mode = value.get("sync_mode")
    for label, field in (
        ("run_id", run_id),
        ("pipeline_id", pipeline_id),
        ("source_profile", source_profile),
        ("sync_mode", sync_mode),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"pathway portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("pathway portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("pathway portable summary summary.gate_verdict must be pass or fail")
    backpressure_batches_ceiling = summary.get("backpressure_batches_ceiling", 64)
    if type(backpressure_batches_ceiling) is not int or backpressure_batches_ceiling < 1:
        raise InputError(
            "pathway portable summary summary.backpressure_batches_ceiling "
            "must be a positive int"
        )
    for key in ("operator_count", "operators_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"pathway portable summary summary.{key} must be a non-negative int")
    operator_count = summary["operator_count"]
    operators_passed = summary["operators_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("operator_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("pathway portable summary operator_results must be a non-empty array")
    if len(raw_rows) != operator_count:
        raise InputError(
            "pathway portable summary operator_results length must match summary.operator_count"
        )
    operators: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"pathway portable summary operator_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        operator_key = row.get("operator_key")
        batches_required = row.get("batches_required")
        batches_committed = row.get("batches_committed")
        watermark_lag_budget = row.get("watermark_lag_budget")
        watermark_lag_observed = row.get("watermark_lag_observed")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(operator_key, str) or not operator_key.strip():
            raise InputError(f"{where} operator_key must be a non-empty string")
        if operator_key in seen:
            raise InputError(f"duplicate operator_key {operator_key!r}")
        seen.add(operator_key)
        if type(batches_required) is not int or batches_required < 1:
            raise InputError(f"{where} batches_required must be a positive int")
        if type(batches_committed) is not int or batches_committed < 0:
            raise InputError(f"{where} batches_committed must be a non-negative int")
        if type(watermark_lag_budget) is not int or watermark_lag_budget < 1:
            raise InputError(f"{where} watermark_lag_budget must be a positive int")
        if type(watermark_lag_observed) is not int or watermark_lag_observed < 0:
            raise InputError(f"{where} watermark_lag_observed must be a non-negative int")
        if batches_committed > batches_required:
            raise InputError(f"{where} batches_committed cannot exceed batches_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            batches_committed == batches_required
            and watermark_lag_observed <= watermark_lag_budget
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match pathway stream operator contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed operators must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "batch_shortfall":
                if batches_committed >= batches_required:
                    raise InputError(f"{where} batch_shortfall requires batches_committed < required")
                if batches_committed >= backpressure_batches_ceiling:
                    raise InputError(
                        f"{where} batch_shortfall requires batches_committed below "
                        "backpressure_batches_ceiling"
                    )
            if gap_verdict == "backpressure_ceiling":
                if batches_committed >= batches_required:
                    raise InputError(
                        f"{where} backpressure_ceiling requires batches_committed < required"
                    )
                if batches_committed < backpressure_batches_ceiling:
                    raise InputError(
                        f"{where} backpressure_ceiling requires batches_committed at "
                        "backpressure_batches_ceiling"
                    )
            if gap_verdict == "lag_overrun":
                if watermark_lag_observed <= watermark_lag_budget:
                    raise InputError(f"{where} lag_overrun requires lag above budget")
                if batches_committed != batches_required:
                    raise InputError(
                        f"{where} lag_overrun requires batches_committed == batches_required"
                    )
        entry: dict[str, Any] = {
            "operator_key": operator_key.strip(),
            "batches_required": batches_required,
            "batches_committed": batches_committed,
            "watermark_lag_budget": watermark_lag_budget,
            "watermark_lag_observed": watermark_lag_observed,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        operators.append(entry)
    if passed_seen != operators_passed:
        raise InputError(
            "pathway portable summary operators_passed must match passed operator rows"
        )
    expected_shortfall = operator_count - operators_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "pathway portable summary coverage_shortfall_count must equal failed operators"
        )
    should_fail = operators_passed != operator_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "pathway portable summary gate_verdict pass requires every stream operator covered"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("pathway portable summary gate_verdict fail requires pipeline gaps")
    return {
        "run_id": run_id.strip(),
        "pipeline_id": pipeline_id.strip(),
        "source_profile": source_profile.strip(),
        "sync_mode": sync_mode.strip(),
        "pathway_schema": _PATHWAY_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "backpressure_batches_ceiling": backpressure_batches_ceiling,
            "operator_count": operator_count,
            "operators_passed": operators_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "operator_results": operators,
    }


def relai_audit_from_pathway_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_pathway_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["operator_results"]:
        if row["passed"]:
            continue
        key = row["operator_key"]
        findings.append({
            "id": f"pathway_{key}"[:80],
            "kind": "risk",
            "pattern": f"pathway:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable pathway.pipeline_rollup/v1 from pathway-ai Pathway incremental "
                "stream distill; no live Pathway cluster traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "pathway_stream_gap",
                "redacted_text": (
                    f"pipeline={validated['pipeline_id']}; profile={validated['source_profile'][:20]}; "
                    f"sync={validated['sync_mode'][:12]}; "
                    f"batches={row['batches_committed']}/{row['batches_required']}; "
                    f"lag={row['watermark_lag_observed']}/{row['watermark_lag_budget']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.pathway-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"pathway portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.pathway-discover-import",
        "benchmark_id": (
            f"pathway:{validated['pipeline_id']}:{validated['source_profile']}:"
            f"{validated['sync_mode']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Pathway per-stream-operator batch commit and watermark lag before ship; "
            "each operator needs committed batches and lag within budget — "
            "not LlamaParse document pages, Haystack RAG components, or LMDeploy inference stages."
        ),
        "findings": findings,
    }