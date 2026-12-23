"""Import portable Microsoft Waza eval rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PASS_STATUSES = frozenset({"pass", "passed", "ok", "success"})


def load_waza_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("waza portable eval summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("waza portable eval summary schema_version must be 1")
    run_id = value.get("run_id")
    eval_name = value.get("eval_name")
    skill = value.get("skill")
    model = value.get("model")
    for label, field in (
        ("run_id", run_id),
        ("eval_name", eval_name),
        ("skill", skill),
        ("model", model),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"waza portable eval summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("waza portable eval summary summary must be an object")
    total = summary.get("total_tests")
    failed = summary.get("failed_tests")
    aggregate_score = summary.get("aggregate_score")
    if type(total) is not int or total < 1:
        raise InputError("waza portable eval summary summary.total_tests must be a positive int")
    if type(failed) is not int or failed < 0 or failed > total:
        raise InputError("waza portable eval summary summary.failed_tests must be in [0, total]")
    if type(aggregate_score) is not int or aggregate_score < 0 or aggregate_score > 100:
        raise InputError("waza portable eval summary summary.aggregate_score must be an int in [0, 100]")
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("waza portable eval summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"waza portable eval summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        test_id = row.get("test_id")
        status = row.get("status")
        summary_text = row.get("summary")
        if not isinstance(test_id, str) or not test_id.strip():
            raise InputError(f"{where} test_id must be a non-empty string")
        if not isinstance(status, str) or not status.strip():
            raise InputError(f"{where} status must be a non-empty string")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failure_kind = row.get("failure_kind", "grader_fail")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "test_id": test_id.strip(),
            "status": status.strip().lower(),
            "failure_kind": (failure_kind or "grader_fail").strip(),
            "summary": summary_text.strip(),
        })
    if failed > 0 and not failures:
        raise InputError("waza portable eval summary failures required when failed_tests > 0")
    return {
        "run_id": run_id.strip(),
        "eval_name": eval_name.strip(),
        "skill": skill.strip(),
        "model": model.strip(),
        "summary": {
            "total_tests": total,
            "failed_tests": failed,
            "aggregate_score": aggregate_score,
        },
        "failures": failures,
    }


def relai_audit_from_waza_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_waza_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        if failure["status"] in _PASS_STATUSES:
            continue
        findings.append({
            "id": f"waza_{failure['test_id']}"[:80],
            "kind": "risk",
            "pattern": f"waza:{failure['failure_kind']}:{failure['test_id']}",
            "confidence": "high",
            "mechanism": (
                "Portable Waza grader-weighted eval rollup; task failed offline without running waza CLI in CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"test={failure['test_id']}; kind={failure['failure_kind']}; "
                    f"{failure['summary'][:120]}"
                ),
            }],
            "source": "tracebench.waza-discover-import",
        })
    gate_status = "pass" if summary["failed_tests"] == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.waza-discover-import",
        "benchmark_id": f"waza:{validated['run_id']}:{validated['skill']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Map microsoft/waza EvaluationOutcome digest to discover; native artifact manifests stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }