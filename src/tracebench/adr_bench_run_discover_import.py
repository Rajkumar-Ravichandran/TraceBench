"""Import portable Uber ADR-Bench execution run rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ADR_SCHEMA = "adr.bench_run_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_ERROR_KINDS = frozenset({"execution_fail", "mcp_anomaly"})


def load_adr_bench_run_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("adr bench run portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("adr bench run portable summary schema_version must be 1")
    report_schema = value.get("adr_schema", _ADR_SCHEMA)
    if report_schema != _ADR_SCHEMA:
        raise InputError(f"adr bench run portable summary adr_schema must be {_ADR_SCHEMA!r}")
    run_id = value.get("run_id")
    benchmark_type = value.get("benchmark_type", "adr_bench")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("adr bench run portable summary run_id must be a non-empty string")
    if not isinstance(benchmark_type, str) or not benchmark_type.strip():
        raise InputError("adr bench run portable summary benchmark_type must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("adr bench run portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("adr bench run portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "failed_task_count", "mcp_anomaly_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"adr bench run portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    failed_count = summary["failed_task_count"]
    mcp_count = summary["mcp_anomaly_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("adr bench run portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    counted_fail = 0
    counted_mcp = 0
    for index, row in enumerate(raw_failures, start=1):
        where = f"adr bench run portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        error_kind = row.get("error_kind")
        success = row.get("success")
        summary_text = row.get("summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if error_kind not in _ERROR_KINDS:
            raise InputError(f"{where} error_kind must be execution_fail or mcp_anomaly")
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if error_kind == "execution_fail" and success:
            raise InputError(f"{where} execution_fail rows require success=false")
        if error_kind == "mcp_anomaly" and success:
            raise InputError(f"{where} mcp_anomaly rows require success=false")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        if error_kind == "execution_fail":
            counted_fail += 1
        else:
            counted_mcp += 1
        failures.append({
            "task_id": task_id.strip(),
            "error_kind": error_kind,
            "success": success,
            "summary": summary_text.strip(),
        })
    if counted_fail != failed_count or counted_mcp != mcp_count:
        raise InputError("adr bench run portable summary failure counts must match failure rows")
    if len(failures) != failed_count + mcp_count:
        raise InputError("adr bench run portable summary failures length must match fail+mcp counts")
    risk = gate_verdict == "fail" or failed_count > 0 or mcp_count > 0
    if risk and not failures:
        raise InputError("adr bench run portable summary failures required when gate would fail")
    if failed_count + mcp_count > task_count:
        raise InputError("adr bench run portable summary failures cannot exceed task_count")
    return {
        "run_id": run_id.strip(),
        "benchmark_type": benchmark_type.strip(),
        "adr_schema": _ADR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "failed_task_count": failed_count,
            "mcp_anomaly_count": mcp_count,
        },
        "failures": failures,
    }


def relai_audit_from_adr_bench_run_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_adr_bench_run_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        task_id = failure["task_id"]
        kind = failure["error_kind"]
        conf = "high" if kind == "mcp_anomaly" else "medium"
        findings.append({
            "id": f"adr_run_{task_id}_{kind}"[:80],
            "kind": "risk",
            "pattern": f"adr-bench-run:{kind}:{task_id}",
            "confidence": conf,
            "mechanism": (
                "Portable adr.bench_run_report/v1 from Uber ADR-Bench execution summary.json distill; "
                "no MCP servers or Claude tasks in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": f"{kind}; success={failure['success']}; {failure['summary'][:100]}",
            }],
            "source": "tracebench.adr-bench-run-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["failed_task_count"] == 0
        and summary["mcp_anomaly_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.adr-bench-run-discover-import",
        "benchmark_id": f"adr-bench-run:{validated['benchmark_type']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest uber/ADR parallel benchmark execution failures before detector tuning; "
            "complements adr.detector_report/v1 confusion rollups."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }