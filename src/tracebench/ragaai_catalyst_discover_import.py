"""Import portable RagaAI Catalyst experiment metric rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_RC_SCHEMA = "ragaai_catalyst.experiment_metric_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "metric_missing",
    "inconclusive",
})


def load_ragaai_catalyst_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("ragaai catalyst portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("ragaai catalyst portable summary schema_version must be 1")
    report_schema = value.get("rc_schema", _RC_SCHEMA)
    if report_schema != _RC_SCHEMA:
        raise InputError(f"ragaai catalyst portable summary rc_schema must be {_RC_SCHEMA!r}")
    run_id = value.get("run_id")
    project_name = value.get("project_name")
    dataset_name = value.get("dataset_name")
    experiment_name = value.get("experiment_name")
    for label, field in (
        ("run_id", run_id),
        ("project_name", project_name),
        ("dataset_name", dataset_name),
        ("experiment_name", experiment_name),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"ragaai catalyst portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("ragaai catalyst portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("ragaai catalyst portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("ragaai catalyst portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("metric_count", "metrics_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"ragaai catalyst portable summary summary.{key} must be a non-negative int")
    metric_count = summary["metric_count"]
    metrics_passed = summary["metrics_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("metric_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("ragaai catalyst portable summary metric_results must be a non-empty array")
    if len(raw_rows) != metric_count:
        raise InputError("ragaai catalyst portable summary metric_results length must match summary.metric_count")
    metrics: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"ragaai catalyst portable summary metric_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        metric_key = row.get("metric_key")
        rows_required = row.get("rows_required")
        rows_observed = row.get("rows_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(metric_key, str) or not metric_key.strip():
            raise InputError(f"{where} metric_key must be a non-empty string")
        if metric_key in seen:
            raise InputError(f"duplicate metric_key {metric_key!r}")
        seen.add(metric_key)
        if type(rows_required) is not int or rows_required < 1:
            raise InputError(f"{where} rows_required must be a positive int")
        if type(rows_observed) is not int or rows_observed < 0:
            raise InputError(f"{where} rows_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if rows_observed > rows_required or pass_count > rows_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // rows_observed if rows_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/rows_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = rows_observed == rows_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match Catalyst experiment metric coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed metrics must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and rows_observed >= rows_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "metric_key": metric_key.strip(),
            "rows_required": rows_required,
            "rows_observed": rows_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        metrics.append(entry)
    if passed_seen != metrics_passed:
        raise InputError("ragaai catalyst portable summary metrics_passed must match passed metric rows")
    expected_shortfall = metric_count - metrics_passed
    if shortfall_count != expected_shortfall:
        raise InputError("ragaai catalyst portable summary coverage_shortfall_count must equal failed metrics")
    should_fail = metrics_passed != metric_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("ragaai catalyst portable summary gate_verdict pass requires every metric covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("ragaai catalyst portable summary gate_verdict fail requires metric gaps")
    return {
        "run_id": run_id.strip(),
        "project_name": project_name.strip(),
        "dataset_name": dataset_name.strip(),
        "experiment_name": experiment_name.strip(),
        "rc_schema": _RC_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "metric_count": metric_count,
            "metrics_passed": metrics_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "metric_results": metrics,
    }


def relai_audit_from_ragaai_catalyst_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_ragaai_catalyst_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["metric_results"]:
        if row["passed"]:
            continue
        key = row["metric_key"]
        findings.append({
            "id": f"rc_{key}"[:80],
            "kind": "risk",
            "pattern": f"ragaai_catalyst:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable ragaai_catalyst.experiment_metric_rollup/v1 from RagaAI Catalyst eval distill; "
                "no Catalyst API or live agent tracing in TraceBench CI."
            ),
            "excerpts": [{
                "role": "experiment_metric_gap",
                "redacted_text": (
                    f"project={validated['project_name']}; dataset={validated['dataset_name']}; "
                    f"rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['rows_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.ragaai-catalyst-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"ragaai catalyst portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.ragaai-catalyst-discover-import",
        "benchmark_id": (
            f"ragaai_catalyst:{validated['project_name']}:{validated['experiment_name']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest RagaAI Catalyst per-metric dataset row coverage before ship; "
            "each experiment metric column needs full rows and threshold pass rate — not Deepeval pytest goldens alone."
        ),
        "findings": findings,
    }