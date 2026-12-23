"""Import portable Tool Eval Bench rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PASS_STATUSES = frozenset({"pass", "passed", "ok", "success"})


def load_teb_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("tool eval bench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("tool eval bench portable summary schema_version must be 1")
    run_id = value.get("run_id")
    stack_label = value.get("stack_label")
    model = value.get("model")
    for label, field in (("run_id", run_id), ("stack_label", stack_label), ("model", model)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"tool eval bench portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("tool eval bench portable summary summary must be an object")
    total = summary.get("total_scenarios")
    failed = summary.get("failed_scenarios")
    final_score = summary.get("final_score")
    if type(total) is not int or total < 1:
        raise InputError("tool eval bench portable summary summary.total_scenarios must be a positive int")
    if type(failed) is not int or failed < 0 or failed > total:
        raise InputError("tool eval bench portable summary summary.failed_scenarios must be in [0, total]")
    if type(final_score) is not int or final_score < 0 or final_score > 100:
        raise InputError("tool eval bench portable summary summary.final_score must be an int in [0, 100]")
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("tool eval bench portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"tool eval bench portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        scenario_id = row.get("scenario_id")
        status = row.get("status")
        summary_text = row.get("summary")
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise InputError(f"{where} scenario_id must be a non-empty string")
        if not isinstance(status, str) or not status.strip():
            raise InputError(f"{where} status must be a non-empty string")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failure_kind = row.get("failure_kind", "scenario_fail")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "scenario_id": scenario_id.strip(),
            "status": status.strip().lower(),
            "failure_kind": (failure_kind or "scenario_fail").strip(),
            "summary": summary_text.strip(),
        })
    if failed > 0 and not failures:
        raise InputError("tool eval bench portable summary failures required when failed_scenarios > 0")
    return {
        "run_id": run_id.strip(),
        "stack_label": stack_label.strip(),
        "model": model.strip(),
        "summary": {"total_scenarios": total, "failed_scenarios": failed, "final_score": final_score},
        "failures": failures,
    }


def relai_audit_from_teb_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_teb_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        if failure["status"] in _PASS_STATUSES:
            continue
        findings.append({
            "id": f"teb_{failure['scenario_id']}"[:80],
            "kind": "risk",
            "pattern": f"teb:{failure['failure_kind']}:{failure['scenario_id']}",
            "confidence": "high",
            "mechanism": (
                "Portable Tool Eval Bench rollup; deterministic tool-call scenario failed offline."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"scenario={failure['scenario_id']}; kind={failure['failure_kind']}; "
                    f"{failure['summary'][:120]}"
                ),
            }],
            "source": "tracebench.teb-discover-import",
        })
    gate_status = "pass" if summary["failed_scenarios"] == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.teb-discover-import",
        "benchmark_id": f"teb:{validated['run_id']}:{validated['stack_label']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Map SeraphimSerapis/tool-eval-bench portable scenario rollup to discover; live endpoint runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }