"""Import portable Roller bench-report rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ROLLER_REPORT_SCHEMA = "roller.bench_report/v1"


def load_roller_bench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("roller bench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("roller bench portable summary schema_version must be 1")
    report_schema = value.get("roller_report_schema", _ROLLER_REPORT_SCHEMA)
    if report_schema != _ROLLER_REPORT_SCHEMA:
        raise InputError(
            f"roller bench portable summary roller_report_schema must be {_ROLLER_REPORT_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    benchmark_id = value.get("benchmark_id")
    model = value.get("model")
    harness = value.get("harness")
    for label, field in (
        ("run_id", run_id),
        ("benchmark_id", benchmark_id),
        ("model", model),
        ("harness", harness),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"roller bench portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("roller bench portable summary summary must be an object")
    task_count = summary.get("task_count")
    scored_count = summary.get("scored_count")
    unscored_count = summary.get("unscored_count")
    for key in ("task_count", "scored_count", "unscored_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"roller bench portable summary summary.{key} must be a non-negative int")
    if scored_count + unscored_count != task_count:
        raise InputError(
            "roller bench portable summary scored_count + unscored_count must equal task_count"
        )
    task_count = summary["task_count"]
    scored_count = summary["scored_count"]
    unscored_count = summary["unscored_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("roller bench portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"roller bench portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        summary_text = row.get("summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        status = row.get("status", "unscored")
        if not isinstance(status, str) or not status.strip():
            raise InputError(f"{where} status must be a non-empty string")
        failure_kind = row.get("failure_kind", "unscored")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "task_id": task_id.strip(),
            "status": status.strip(),
            "failure_kind": (failure_kind or "unscored").strip(),
            "summary": summary_text.strip(),
        })
    if unscored_count > 0 and not failures:
        raise InputError("roller bench portable summary failures required when unscored_count > 0")
    if unscored_count > 0 and len(failures) < unscored_count:
        raise InputError("roller bench portable summary failures must cover unscored tasks")
    return {
        "run_id": run_id.strip(),
        "benchmark_id": benchmark_id.strip(),
        "model": model.strip(),
        "harness": harness.strip(),
        "roller_report_schema": _ROLLER_REPORT_SCHEMA,
        "summary": {
            "task_count": task_count,
            "scored_count": scored_count,
            "unscored_count": unscored_count,
        },
        "failures": failures,
    }


def relai_audit_from_roller_bench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_roller_bench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        task_id = failure["task_id"]
        findings.append({
            "id": f"rb_{task_id}"[:80],
            "kind": "risk",
            "pattern": f"roller-bench:{failure['failure_kind']}:{task_id}",
            "confidence": "high",
            "mechanism": (
                "Portable Roller bench_report/v1 rollup; unscored bench samples imply "
                "hold without running roller collect in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task_id}; status={failure['status']}; "
                    f"kind={failure['failure_kind']}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.roller-bench-discover-import",
        })
    gate_status = "pass" if summary["unscored_count"] == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.roller-bench-discover-import",
        "benchmark_id": (
            f"roller:{validated['benchmark_id']}:{validated['run_id']}:{validated['harness']}"
        ),
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest Valen-Team/Roller roller bench report JSON into discover; "
            "Docker harness collect stays outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }