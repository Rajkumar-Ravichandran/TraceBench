"""Import portable RELAI agent-eval-loop summarize comparison rollups into discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_RELAI_LOOP_SCHEMA = "relai_loop.compare_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_OBSERVED_CHANGES = frozenset({"higher", "lower", "unchanged", "unknown"})


def load_agent_eval_loop_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agent eval loop portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agent eval loop portable summary schema_version must be 1")
    report_schema = value.get("relai_loop_schema", _RELAI_LOOP_SCHEMA)
    if report_schema != _RELAI_LOOP_SCHEMA:
        raise InputError(
            f"agent eval loop portable summary relai_loop_schema must be {_RELAI_LOOP_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    candidate_label = value.get("candidate_label")
    baseline_label = value.get("baseline_label")
    for label, field in (
        ("run_id", run_id),
        ("candidate_label", candidate_label),
        ("baseline_label", baseline_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agent eval loop portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agent eval loop portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agent eval loop portable summary summary.gate_verdict must be pass or fail")
    for key in ("compared_tests", "regression_count", "warning_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"agent eval loop portable summary summary.{key} must be a non-negative int")
    compared = summary["compared_tests"]
    regressions = summary["regression_count"]
    warnings = summary["warning_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("agent eval loop portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    counted_regressions = 0
    for index, row in enumerate(raw_failures, start=1):
        where = f"agent eval loop portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        test = row.get("test")
        observed_change = row.get("observed_change")
        delta = row.get("delta")
        baseline_mean = row.get("baseline_mean")
        candidate_mean = row.get("candidate_mean")
        summary_text = row.get("summary")
        if not isinstance(test, str) or not test.strip():
            raise InputError(f"{where} test must be a non-empty string")
        if observed_change not in _OBSERVED_CHANGES:
            raise InputError(f"{where} observed_change must be higher, lower, unchanged, or unknown")
        if not isinstance(delta, (int, float)):
            raise InputError(f"{where} delta must be a number")
        if not isinstance(baseline_mean, (int, float)) or not isinstance(candidate_mean, (int, float)):
            raise InputError(f"{where} baseline_mean and candidate_mean must be numbers")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        if observed_change == "lower" and delta < 0:
            counted_regressions += 1
        failures.append({
            "test": test.strip(),
            "observed_change": observed_change,
            "delta": float(delta),
            "baseline_mean": float(baseline_mean),
            "candidate_mean": float(candidate_mean),
            "summary": summary_text.strip(),
        })
    if counted_regressions != regressions:
        raise InputError("agent eval loop portable summary regression_count must match lower+delta<0 rows")
    if len(failures) != regressions:
        raise InputError("agent eval loop portable summary failures length must match regression_count")
    risk = gate_verdict == "fail" or regressions > 0
    if risk and not failures:
        raise InputError("agent eval loop portable summary failures required when gate would fail")
    if regressions > compared:
        raise InputError("agent eval loop portable summary regressions cannot exceed compared_tests")
    return {
        "run_id": run_id.strip(),
        "candidate_label": candidate_label.strip(),
        "baseline_label": baseline_label.strip(),
        "relai_loop_schema": _RELAI_LOOP_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "compared_tests": compared,
            "regression_count": regressions,
            "warning_count": warnings,
        },
        "failures": failures,
    }


def relai_audit_from_agent_eval_loop_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agent_eval_loop_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        test = failure["test"]
        findings.append({
            "id": f"rel_{test.replace('/', '_')}"[:80],
            "kind": "risk",
            "pattern": f"relai-loop:compare:{test}",
            "confidence": "high" if failure["delta"] <= -0.2 else "medium",
            "mechanism": (
                "Portable relai_loop.compare_report/v1 from agent-eval-loop summarize --json; "
                "no Harbor discovery container in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"delta={failure['delta']:.3f}; baseline_mean={failure['baseline_mean']:.3f}; "
                    f"candidate_mean={failure['candidate_mean']:.3f}; {failure['summary'][:80]}"
                ),
            }],
            "source": "tracebench.agent-eval-loop-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["regression_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.agent-eval-loop-discover-import",
        "benchmark_id": (
            f"relai-loop:{validated['baseline_label']}:{validated['candidate_label']}:{validated['run_id']}"
        ),
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest relai-ai/agent-eval-loop Harbor summarize comparisons into discover; "
            "freeze drift vs baseline stays out of CI sandboxes."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }