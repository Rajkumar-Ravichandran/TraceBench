"""Import portable PandaProbe eval-run rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PP_SCHEMA = "pandaprobe.eval_run_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "judge_fail",
    "metric_threshold",
    "span_error",
    "eval_timeout",
    "harness_error",
    "inconclusive",
})


def load_pandaprobe_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("pandaprobe portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("pandaprobe portable summary schema_version must be 1")
    report_schema = value.get("pp_schema", _PP_SCHEMA)
    if report_schema != _PP_SCHEMA:
        raise InputError(f"pandaprobe portable summary pp_schema must be {_PP_SCHEMA!r}")
    run_id = value.get("run_id")
    project_name = value.get("project_name")
    eval_run_name = value.get("eval_run_name")
    for label, field in (("run_id", run_id), ("project_name", project_name), ("eval_run_name", eval_run_name)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"pandaprobe portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("pandaprobe portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("pandaprobe portable summary summary.gate_verdict must be pass or fail")
    for key in ("trace_count", "passed_traces", "metric_fail_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"pandaprobe portable summary summary.{key} must be a non-negative int")
    trace_count = summary["trace_count"]
    passed_traces = summary["passed_traces"]
    metric_fails = summary["metric_fail_count"]
    raw_traces = value.get("trace_results")
    if not isinstance(raw_traces, list) or not raw_traces:
        raise InputError("pandaprobe portable summary trace_results must be a non-empty array")
    if len(raw_traces) != trace_count:
        raise InputError("pandaprobe portable summary trace_results length must match summary.trace_count")
    traces: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    metric_fail_seen = 0
    for index, row in enumerate(raw_traces, start=1):
        where = f"pandaprobe portable summary trace_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        trace_id = row.get("trace_id")
        session_id = row.get("session_id")
        passed = row.get("passed")
        metrics_failed = row.get("metrics_failed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(trace_id, str) or not trace_id.strip():
            raise InputError(f"{where} trace_id must be a non-empty string")
        if trace_id in seen:
            raise InputError(f"duplicate trace_id {trace_id!r}")
        seen.add(trace_id)
        if session_id is not None and (not isinstance(session_id, str) or not session_id.strip()):
            raise InputError(f"{where} session_id must be a non-empty string when provided")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        if not isinstance(metrics_failed, list):
            raise InputError(f"{where} metrics_failed must be an array")
        for m_index, metric in enumerate(metrics_failed, start=1):
            if not isinstance(metric, str) or not metric.strip():
                raise InputError(f"{where} metrics_failed[{m_index}] must be a non-empty string")
        if passed:
            passed_seen += 1
            if metrics_failed:
                raise InputError(f"{where} passed traces must have empty metrics_failed")
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed traces must not include gap_verdict or failure_summary")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a scored PandaProbe gap verdict when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary must be a non-empty string when passed is false")
            if gap_verdict == "metric_threshold" or metrics_failed:
                metric_fail_seen += 1
        traces.append({
            "trace_id": trace_id.strip(),
            "session_id": session_id.strip() if isinstance(session_id, str) else None,
            "passed": passed,
            "metrics_failed": [m.strip() for m in metrics_failed],
            "gap_verdict": gap_verdict,
            "failure_summary": failure_summary.strip() if isinstance(failure_summary, str) else None,
        })
    if passed_seen != passed_traces:
        raise InputError("pandaprobe portable summary summary.passed_traces must match trace_results")
    if metric_fail_seen != metric_fails:
        raise InputError("pandaprobe portable summary metric_fail_count must match metric failures")
    if passed_traces > trace_count:
        raise InputError("pandaprobe portable summary passed_traces cannot exceed trace_count")
    if gate_verdict == "pass" and passed_traces < trace_count:
        raise InputError("pandaprobe portable summary gate_verdict pass requires all traces to pass")
    return {
        "run_id": run_id.strip(),
        "project_name": project_name.strip(),
        "eval_run_name": eval_run_name.strip(),
        "pp_schema": _PP_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "trace_count": trace_count,
            "passed_traces": passed_traces,
            "metric_fail_count": metric_fails,
        },
        "trace_results": traces,
    }


def relai_audit_from_pandaprobe_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_pandaprobe_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["trace_results"]:
        if row["passed"]:
            continue
        gap = row["gap_verdict"]
        metric_note = ""
        if row["metrics_failed"]:
            metric_note = f"; metrics={','.join(row['metrics_failed'][:3])}"
        conf = "high" if gap in {"judge_fail", "metric_threshold", "span_error"} else "medium"
        findings.append({
            "id": f"pp_{row['trace_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"pandaprobe:{gap}:{row['trace_id']}",
            "confidence": conf,
            "mechanism": (
                "Portable pandaprobe.eval_run_rollup/v1 from PandaProbe eval-run distill; "
                "no PandaProbe server or LLM judge calls in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"project={validated['project_name']}; run={validated['eval_run_name']}; "
                    f"{gap}: {row['failure_summary'][:72]}{metric_note}"
                )[:200],
            }],
            "source": "tracebench.pandaprobe-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["passed_traces"] == summary["trace_count"]
        and summary["metric_fail_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.pandaprobe-discover-import",
        "benchmark_id": f"pandaprobe:{validated['project_name']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest PandaProbe trace/session eval runs before shipping agent observability claims; "
            "pairs with Tracely gate manifests and EvalView golden diff discover paths."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }