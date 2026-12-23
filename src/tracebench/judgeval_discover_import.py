"""Import portable Judgeval agent-judge label rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_JV_SCHEMA = "judgeval.judge_label_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "judge_missing",
    "inconclusive",
})


def load_judgeval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("judgeval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("judgeval portable summary schema_version must be 1")
    report_schema = value.get("jv_schema", _JV_SCHEMA)
    if report_schema != _JV_SCHEMA:
        raise InputError(f"judgeval portable summary jv_schema must be {_JV_SCHEMA!r}")
    run_id = value.get("run_id")
    project_name = value.get("project_name")
    eval_run_label = value.get("eval_run_label")
    for label, field in (("run_id", run_id), ("project_name", project_name), ("eval_run_label", eval_run_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"judgeval portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("judgeval portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("judgeval portable summary summary.gate_verdict must be pass or fail")
    min_positive_rate_milli = summary.get("min_positive_rate_milli", 850)
    if type(min_positive_rate_milli) is not int or min_positive_rate_milli < 0 or min_positive_rate_milli > 1000:
        raise InputError("judgeval portable summary summary.min_positive_rate_milli must be 0-1000")
    for key in ("judge_count", "judges_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"judgeval portable summary summary.{key} must be a non-negative int")
    judge_count = summary["judge_count"]
    judges_passed = summary["judges_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("judge_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("judgeval portable summary judge_results must be a non-empty array")
    if len(raw_rows) != judge_count:
        raise InputError("judgeval portable summary judge_results length must match summary.judge_count")
    metrics: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"judgeval portable summary judge_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        judge_key = row.get("judge_key")
        traces_required = row.get("traces_required")
        traces_observed = row.get("traces_observed")
        label_positive_count = row.get("label_positive_count")
        positive_rate_milli = row.get("positive_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(judge_key, str) or not judge_key.strip():
            raise InputError(f"{where} judge_key must be a non-empty string")
        if judge_key in seen:
            raise InputError(f"duplicate judge_key {judge_key!r}")
        seen.add(judge_key)
        if type(traces_required) is not int or traces_required < 1:
            raise InputError(f"{where} traces_required must be a positive int")
        if type(traces_observed) is not int or traces_observed < 0:
            raise InputError(f"{where} traces_observed must be a non-negative int")
        if type(label_positive_count) is not int or label_positive_count < 0:
            raise InputError(f"{where} label_positive_count must be a non-negative int")
        if traces_observed > traces_required or label_positive_count > traces_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(positive_rate_milli) is not int or positive_rate_milli < 0 or positive_rate_milli > 1000:
            raise InputError(f"{where} positive_rate_milli must be 0-1000")
        expected_rate = (1000 * label_positive_count) // traces_observed if traces_observed else 0
        if positive_rate_milli != expected_rate:
            raise InputError(f"{where} positive_rate_milli must match label_positive_count/traces_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = traces_observed == traces_required and positive_rate_milli >= min_positive_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match judgeval judge coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed judges must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and traces_observed >= traces_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and positive_rate_milli >= min_positive_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "judge_key": judge_key.strip(),
            "traces_required": traces_required,
            "traces_observed": traces_observed,
            "label_positive_count": label_positive_count,
            "positive_rate_milli": positive_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        metrics.append(entry)
    if passed_seen != judges_passed:
        raise InputError("judgeval portable summary judges_passed must match passed judge rows")
    expected_shortfall = judge_count - judges_passed
    if shortfall_count != expected_shortfall:
        raise InputError("judgeval portable summary coverage_shortfall_count must equal failed judges")
    should_fail = judges_passed != judge_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("judgeval portable summary gate_verdict pass requires every judge covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("judgeval portable summary gate_verdict fail requires judge gaps")
    return {
        "run_id": run_id.strip(),
        "project_name": project_name.strip(),
        "eval_run_label": eval_run_label.strip(),
        "jv_schema": _JV_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_positive_rate_milli": min_positive_rate_milli,
            "judge_count": judge_count,
            "judges_passed": judges_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "judge_results": metrics,
    }


def relai_audit_from_judgeval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_judgeval_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_positive_rate_milli"]
    for row in validated["judge_results"]:
        if row["passed"]:
            continue
        name = row["judge_key"]
        findings.append({
            "id": f"jv_{name}"[:80],
            "kind": "risk",
            "pattern": f"judgeval:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable judgeval.judge_label_rollup/v1 from Judgment Labs judge label distill; "
                "no Judgment API or live OTel traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "judge_trace_gap",
                "redacted_text": (
                    f"config={validated['project_name']}; rate={row['positive_rate_milli']}/{floor}; "
                    f"n={row['label_positive_count']}/{row['traces_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.judgeval-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"judgeval portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.judgeval-discover-import",
        "benchmark_id": (
            f"judgeval:{validated['project_name']}:{validated['eval_run_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Judgeval agent-judge label gaps before ship; "
            "each judge needs full production trace window and positive-label rate floor — not one lucky batch."
        ),
        "findings": findings,
    }