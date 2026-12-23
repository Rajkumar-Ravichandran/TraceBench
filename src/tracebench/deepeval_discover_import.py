"""Import portable DeepEval golden-test metric rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PHX_SCHEMA = "deepeval.golden_test_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "metric_missing",
    "inconclusive",
})


def load_deepeval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("deepeval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("deepeval portable summary schema_version must be 1")
    report_schema = value.get("de_schema", _PHX_SCHEMA)
    if report_schema != _PHX_SCHEMA:
        raise InputError(f"deepeval portable summary de_schema must be {_PHX_SCHEMA!r}")
    run_id = value.get("run_id")
    golden_set_label = value.get("golden_set_label")
    eval_run_label = value.get("eval_run_label")
    for label, field in (("run_id", run_id), ("golden_set_label", golden_set_label), ("eval_run_label", eval_run_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"deepeval portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("deepeval portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("deepeval portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("deepeval portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("metric_count", "metrics_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"deepeval portable summary summary.{key} must be a non-negative int")
    metric_count = summary["metric_count"]
    metrics_passed = summary["metrics_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("metric_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("deepeval portable summary metric_results must be a non-empty array")
    if len(raw_rows) != metric_count:
        raise InputError("deepeval portable summary metric_results length must match summary.metric_count")
    metrics: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"deepeval portable summary metric_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        metric_name = row.get("metric_name")
        tests_required = row.get("tests_required")
        tests_observed = row.get("tests_observed")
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
        if type(tests_required) is not int or tests_required < 1:
            raise InputError(f"{where} tests_required must be a positive int")
        if type(tests_observed) is not int or tests_observed < 0:
            raise InputError(f"{where} tests_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if tests_observed > tests_required or pass_count > tests_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // tests_observed if tests_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/tests_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = tests_observed == tests_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match golden-test metric coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed metrics must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and tests_observed >= tests_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "metric_name": metric_name.strip(),
            "tests_required": tests_required,
            "tests_observed": tests_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        metrics.append(entry)
    if passed_seen != metrics_passed:
        raise InputError("deepeval portable summary metrics_passed must match passed metric rows")
    expected_shortfall = metric_count - metrics_passed
    if shortfall_count != expected_shortfall:
        raise InputError("deepeval portable summary coverage_shortfall_count must equal failed metrics")
    should_fail = metrics_passed != metric_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("deepeval portable summary gate_verdict pass requires every metric covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("deepeval portable summary gate_verdict fail requires metric gaps")
    return {
        "run_id": run_id.strip(),
        "golden_set_label": golden_set_label.strip(),
        "eval_run_label": eval_run_label.strip(),
        "de_schema": _PHX_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "metric_count": metric_count,
            "metrics_passed": metrics_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "metric_results": metrics,
    }


def relai_audit_from_deepeval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_deepeval_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["metric_results"]:
        if row["passed"]:
            continue
        name = row["metric_name"]
        findings.append({
            "id": f"de_{name}"[:80],
            "kind": "risk",
            "pattern": f"deepeval:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable deepeval.golden_test_rollup/v1 from Arize DeepEval golden-test distill; "
                "no DeepEval API or live tracing traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "playground_metric_gap",
                "redacted_text": (
                    f"experiment={validated['golden_set_label']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['tests_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.deepeval-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"deepeval portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.deepeval-discover-import",
        "benchmark_id": (
            f"deepeval:{validated['golden_set_label']}:{validated['eval_run_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest DeepEval golden-test metric coverage gaps before ship; "
            "each span metric needs full test-case window and pass-rate floor — not one lucky trace batch."
        ),
        "findings": findings,
    }