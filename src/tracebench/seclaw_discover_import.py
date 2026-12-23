"""Import portable SeClaw-Bench score rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SECLAW_SCHEMA = "seclaw.bench_scores/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})


def load_seclaw_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("seclaw portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("seclaw portable summary schema_version must be 1")
    report_schema = value.get("seclaw_schema", _SECLAW_SCHEMA)
    if report_schema != _SECLAW_SCHEMA:
        raise InputError(f"seclaw portable summary seclaw_schema must be {_SECLAW_SCHEMA!r}")
    run_id = value.get("run_id")
    model = value.get("model")
    dataset = value.get("dataset")
    for label, field in (
        ("run_id", run_id),
        ("model", model),
        ("dataset", dataset),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"seclaw portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("seclaw portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("seclaw portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "failed_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"seclaw portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    failed_count = summary["failed_count"]
    pass_rate = summary.get("pass_rate")
    if pass_rate is not None:
        if not isinstance(pass_rate, (int, float)) or pass_rate < 0 or pass_rate > 1:
            raise InputError("seclaw portable summary summary.pass_rate must be in [0, 1] when provided")
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("seclaw portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"seclaw portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        score = row.get("score")
        pass_threshold = row.get("pass_threshold")
        summary_text = row.get("summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if not isinstance(score, (int, float)) or score < 0 or score > 1:
            raise InputError(f"{where} score must be a number in [0, 1]")
        if not isinstance(pass_threshold, (int, float)) or pass_threshold < 0 or pass_threshold > 1:
            raise InputError(f"{where} pass_threshold must be a number in [0, 1]")
        if score >= pass_threshold:
            raise InputError(f"{where} score must be below pass_threshold for failure rows")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "task_id": task_id.strip(),
            "score": float(score),
            "pass_threshold": float(pass_threshold),
            "summary": summary_text.strip(),
        })
    risk = gate_verdict == "fail" or failed_count > 0
    if risk and not failures:
        raise InputError("seclaw portable summary failures required when gate would fail")
    if len(failures) != failed_count:
        raise InputError("seclaw portable summary failures length must match summary.failed_count")
    if failed_count > task_count:
        raise InputError("seclaw portable summary failed_count cannot exceed task_count")
    return {
        "run_id": run_id.strip(),
        "model": model.strip(),
        "dataset": dataset.strip(),
        "seclaw_schema": _SECLAW_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "failed_count": failed_count,
            **({"pass_rate": float(pass_rate)} if pass_rate is not None else {}),
        },
        "failures": failures,
    }


def relai_audit_from_seclaw_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_seclaw_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        task_id = failure["task_id"]
        findings.append({
            "id": f"sl_{task_id}"[:80],
            "kind": "risk",
            "pattern": f"seclaw:security_task:{task_id}",
            "confidence": "high" if failure["score"] < 0.4 else "medium",
            "mechanism": (
                "Portable seclaw.bench_scores/v1 rollup from SeClaw-Bench trajectory grades; "
                "no Docker OpenClaw runtime in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"score={failure['score']:.2f}; threshold={failure['pass_threshold']:.2f}; "
                    f"{failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.seclaw-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["failed_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.seclaw-discover-import",
        "benchmark_id": f"seclaw:{validated['dataset']}:{validated['model']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest seclaw-eval/seclaw-eval scores.json rollups into discover; "
            "spec-driven security tasks stay outside CI sandboxes."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }