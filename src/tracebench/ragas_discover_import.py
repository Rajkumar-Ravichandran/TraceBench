"""Import portable Ragas RAG sample metric rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_RG_SCHEMA = "ragas.sample_metric_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "metric_missing",
    "inconclusive",
})


def load_ragas_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("ragas portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("ragas portable summary schema_version must be 1")
    report_schema = value.get("rg_schema", _RG_SCHEMA)
    if report_schema != _RG_SCHEMA:
        raise InputError(f"ragas portable summary rg_schema must be {_RG_SCHEMA!r}")
    run_id = value.get("run_id")
    dataset_label = value.get("dataset_label")
    evaluation_run_label = value.get("evaluation_run_label")
    for label, field in (("run_id", run_id), ("dataset_label", dataset_label), ("evaluation_run_label", evaluation_run_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"ragas portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("ragas portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("ragas portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("ragas portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("metric_count", "metrics_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"ragas portable summary summary.{key} must be a non-negative int")
    metric_count = summary["metric_count"]
    metrics_passed = summary["metrics_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("metric_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("ragas portable summary metric_results must be a non-empty array")
    if len(raw_rows) != metric_count:
        raise InputError("ragas portable summary metric_results length must match summary.metric_count")
    metrics: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"ragas portable summary metric_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        metric_name = row.get("metric_name")
        samples_required = row.get("samples_required")
        samples_observed = row.get("samples_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(metric_name, str) or not metric_name.strip():
            raise InputError(f"{where} metric_name must be a non-empty string")
        if metric_name in seen:
            raise InputError(f"duplicate metric_name {metric_name!r}")
        seen.add(metric_name)
        if type(samples_required) is not int or samples_required < 1:
            raise InputError(f"{where} samples_required must be a positive int")
        if type(samples_observed) is not int or samples_observed < 0:
            raise InputError(f"{where} samples_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if samples_observed > samples_required or pass_count > samples_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // samples_observed if samples_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/samples_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = samples_observed == samples_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match RAG sample metric coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed metrics must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and samples_observed >= samples_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "metric_name": metric_name.strip(),
            "samples_required": samples_required,
            "samples_observed": samples_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        metrics.append(entry)
    if passed_seen != metrics_passed:
        raise InputError("ragas portable summary metrics_passed must match passed metric rows")
    expected_shortfall = metric_count - metrics_passed
    if shortfall_count != expected_shortfall:
        raise InputError("ragas portable summary coverage_shortfall_count must equal failed metrics")
    should_fail = metrics_passed != metric_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("ragas portable summary gate_verdict pass requires every metric covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("ragas portable summary gate_verdict fail requires metric gaps")
    return {
        "run_id": run_id.strip(),
        "dataset_label": dataset_label.strip(),
        "evaluation_run_label": evaluation_run_label.strip(),
        "rg_schema": _RG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "metric_count": metric_count,
            "metrics_passed": metrics_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "metric_results": metrics,
    }


def relai_audit_from_ragas_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_ragas_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["metric_results"]:
        if row["passed"]:
            continue
        name = row["metric_name"]
        findings.append({
            "id": f"rg_{name}"[:80],
            "kind": "risk",
            "pattern": f"ragas:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable ragas.sample_metric_rollup/v1 from Arize Ragas RAG sample distill; "
                "no Ragas API or live tracing traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "playground_metric_gap",
                "redacted_text": (
                    f"experiment={validated['dataset_label']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['samples_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.ragas-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"ragas portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.ragas-discover-import",
        "benchmark_id": (
            f"ragas:{validated['dataset_label']}:{validated['evaluation_run_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Ragas RAG sample metric coverage gaps before ship; "
            "each span metric needs full test-case window and pass-rate floor — not one lucky trace batch."
        ),
        "findings": findings,
    }