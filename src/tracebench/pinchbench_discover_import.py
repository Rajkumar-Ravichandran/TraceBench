"""Import portable PinchBench OpenClaw task rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PINCHBENCH_SCHEMA = "pinchbench.run_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})


def load_pinchbench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("pinchbench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("pinchbench portable summary schema_version must be 1")
    report_schema = value.get("pinchbench_schema", _PINCHBENCH_SCHEMA)
    if report_schema != _PINCHBENCH_SCHEMA:
        raise InputError(
            f"pinchbench portable summary pinchbench_schema must be {_PINCHBENCH_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    model = value.get("model")
    for label, field in (("run_id", run_id), ("model", model)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"pinchbench portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("pinchbench portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("pinchbench portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "failed_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"pinchbench portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    failed_count = summary["failed_count"]
    mean_norm = summary.get("mean_normalized_score")
    if mean_norm is not None:
        if not isinstance(mean_norm, (int, float)) or mean_norm < 0 or mean_norm > 1:
            raise InputError(
                "pinchbench portable summary summary.mean_normalized_score must be in [0, 1] when provided"
            )
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("pinchbench portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"pinchbench portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        category = row.get("category", "")
        normalized_score = row.get("normalized_score")
        pass_threshold = row.get("pass_threshold")
        summary_text = row.get("summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if not isinstance(category, str):
            raise InputError(f"{where} category must be a string")
        if not isinstance(normalized_score, (int, float)) or normalized_score < 0 or normalized_score > 1:
            raise InputError(f"{where} normalized_score must be a number in [0, 1]")
        if not isinstance(pass_threshold, (int, float)) or pass_threshold < 0 or pass_threshold > 1:
            raise InputError(f"{where} pass_threshold must be a number in [0, 1]")
        if normalized_score >= pass_threshold:
            raise InputError(f"{where} normalized_score must be below pass_threshold for failure rows")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "task_id": task_id.strip(),
            "category": category.strip(),
            "normalized_score": float(normalized_score),
            "pass_threshold": float(pass_threshold),
            "summary": summary_text.strip(),
        })
    risk = gate_verdict == "fail" or failed_count > 0
    if risk and not failures:
        raise InputError("pinchbench portable summary failures required when gate would fail")
    if len(failures) != failed_count:
        raise InputError("pinchbench portable summary failures length must match summary.failed_count")
    if failed_count > task_count:
        raise InputError("pinchbench portable summary failed_count cannot exceed task_count")
    bench_ver = value.get("benchmark_version")
    if bench_ver is not None and (not isinstance(bench_ver, str) or not bench_ver.strip()):
        raise InputError("pinchbench portable summary benchmark_version must be a non-empty string when provided")
    return {
        "run_id": run_id.strip(),
        "model": model.strip(),
        "benchmark_version": (bench_ver or "").strip() or None,
        "pinchbench_schema": _PINCHBENCH_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "failed_count": failed_count,
            **({"mean_normalized_score": float(mean_norm)} if mean_norm is not None else {}),
        },
        "failures": failures,
    }


def relai_audit_from_pinchbench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_pinchbench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        task_id = failure["task_id"]
        category = failure["category"] or "uncategorized"
        findings.append({
            "id": f"pb_{task_id}"[:80],
            "kind": "risk",
            "pattern": f"pinchbench:{category}:{task_id}",
            "confidence": "high" if failure["normalized_score"] < 0.3 else "medium",
            "mechanism": (
                "Portable pinchbench.run_report/v1 rollup from PinchBench task grades; "
                "no live OpenClaw runtime in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"category={category}; score={failure['normalized_score']:.2f}; "
                    f"threshold={failure['pass_threshold']:.2f}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.pinchbench-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["failed_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.pinchbench-discover-import",
        "benchmark_id": f"pinchbench:{validated['model']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest pinchbench/skill leaderboard task grades into discover; "
            "live OpenClaw runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }