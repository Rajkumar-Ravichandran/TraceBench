"""Import portable Opik experiment metric rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_OPIK_SCHEMA = "opik.experiment_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "metric_missing",
    "inconclusive",
})


def load_opik_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("opik portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("opik portable summary schema_version must be 1")
    report_schema = value.get("op_schema", _OPIK_SCHEMA)
    if report_schema != _OPIK_SCHEMA:
        raise InputError(f"opik portable summary op_schema must be {_OPIK_SCHEMA!r}")
    run_id = value.get("run_id")
    experiment_label = value.get("experiment_label")
    dataset_label = value.get("dataset_label")
    for label, field in (
        ("run_id", run_id),
        ("experiment_label", experiment_label),
        ("dataset_label", dataset_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"opik portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("opik portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("opik portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("opik portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("metric_count", "metrics_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"opik portable summary summary.{key} must be a non-negative int")
    metric_count = summary["metric_count"]
    metrics_passed = summary["metrics_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_metrics = value.get("metric_results")
    if not isinstance(raw_metrics, list) or not raw_metrics:
        raise InputError("opik portable summary metric_results must be a non-empty array")
    if len(raw_metrics) != metric_count:
        raise InputError("opik portable summary metric_results length must match summary.metric_count")
    metrics: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_metrics, start=1):
        where = f"opik portable summary metric_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        metric_name = row.get("metric_name")
        items_required = row.get("items_required")
        items_observed = row.get("items_observed")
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
        if type(items_required) is not int or items_required < 1:
            raise InputError(f"{where} items_required must be a positive int")
        if type(items_observed) is not int or items_observed < 0:
            raise InputError(f"{where} items_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if items_observed > items_required or pass_count > items_observed:
            raise InputError(f"{where} item counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // items_observed if items_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/items_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = items_observed == items_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match experiment metric coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed metrics must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and items_observed >= items_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "metric_name": metric_name.strip(),
            "items_required": items_required,
            "items_observed": items_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        metrics.append(entry)
    if passed_seen != metrics_passed:
        raise InputError("opik portable summary metrics_passed must match passed metric rows")
    expected_shortfall = metric_count - metrics_passed
    if shortfall_count != expected_shortfall:
        raise InputError("opik portable summary coverage_shortfall_count must equal failed metrics")
    should_fail = metrics_passed != metric_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("opik portable summary gate_verdict pass requires every metric covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("opik portable summary gate_verdict fail requires metric gaps")
    return {
        "run_id": run_id.strip(),
        "experiment_label": experiment_label.strip(),
        "dataset_label": dataset_label.strip(),
        "op_schema": _OPIK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "metric_count": metric_count,
            "metrics_passed": metrics_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "metric_results": metrics,
    }


def relai_audit_from_opik_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_opik_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["metric_results"]:
        if row["passed"]:
            continue
        metric_name = row["metric_name"]
        findings.append({
            "id": f"op_{metric_name}"[:80],
            "kind": "risk",
            "pattern": f"opik:{row['gap_verdict']}:{metric_name}",
            "confidence": "high",
            "mechanism": (
                "Portable opik.experiment_rollup/v1 from Opik dataset experiment distill; "
                "no Opik API or live experiment traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "experiment_metric_gap",
                "redacted_text": (
                    f"experiment={validated['experiment_label']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['items_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.opik-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"opik portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.opik-discover-import",
        "benchmark_id": (
            f"opik:{validated['experiment_label']}:{validated['dataset_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Opik experiment metric coverage gaps before ship; "
            "each dataset item must be scored for every configured metric with pass-rate floor — not a single green row."
        ),
        "findings": findings,
    }