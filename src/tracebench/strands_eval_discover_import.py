"""Import portable Strands Evals experiment rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_strands_eval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("strands eval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("strands eval portable summary schema_version must be 1")
    run_id = value.get("run_id")
    experiment_name = value.get("experiment_name")
    model = value.get("model")
    for label, field in (
        ("run_id", run_id),
        ("experiment_name", experiment_name),
        ("model", model),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"strands eval portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("strands eval portable summary summary must be an object")
    total_cases = summary.get("total_cases")
    failed_cases = summary.get("failed_cases")
    overall_score_pct = summary.get("overall_score_pct")
    if type(total_cases) is not int or total_cases < 1:
        raise InputError("strands eval portable summary summary.total_cases must be a positive int")
    if type(failed_cases) is not int or failed_cases < 0 or failed_cases > total_cases:
        raise InputError("strands eval portable summary summary.failed_cases must be in [0, total_cases]")
    if type(overall_score_pct) is not int or overall_score_pct < 0 or overall_score_pct > 100:
        raise InputError(
            "strands eval portable summary summary.overall_score_pct must be an int in [0, 100]"
        )
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("strands eval portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"strands eval portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        case_id = row.get("case_id")
        evaluator = row.get("evaluator", "unknown")
        summary_text = row.get("summary")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError(f"{where} case_id must be a non-empty string")
        if not isinstance(evaluator, str) or not evaluator.strip():
            raise InputError(f"{where} evaluator must be a non-empty string")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failure_kind = row.get("failure_kind", "test_fail")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "case_id": case_id.strip(),
            "evaluator": evaluator.strip(),
            "failure_kind": (failure_kind or "test_fail").strip(),
            "summary": summary_text.strip(),
        })
    if failed_cases > 0 and not failures:
        raise InputError("strands eval portable summary failures required when failed_cases > 0")
    return {
        "run_id": run_id.strip(),
        "experiment_name": experiment_name.strip(),
        "model": model.strip(),
        "summary": {
            "total_cases": total_cases,
            "failed_cases": failed_cases,
            "overall_score_pct": overall_score_pct,
        },
        "failures": failures,
    }


def relai_audit_from_strands_eval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_strands_eval_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        case_id = failure["case_id"]
        findings.append({
            "id": f"se_{case_id}"[:80],
            "kind": "risk",
            "pattern": f"strands-eval:{failure['failure_kind']}:{case_id}",
            "confidence": "high",
            "mechanism": (
                "Portable Strands Evals EvaluationReport rollup; failed cases without "
                "running strands-evals experiments in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"case={case_id}; evaluator={failure['evaluator']}; "
                    f"kind={failure['failure_kind']}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.strands-eval-discover-import",
        })
    gate_status = "pass" if summary["failed_cases"] == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.strands-eval-discover-import",
        "benchmark_id": f"strands-eval:{validated['run_id']}:{validated['experiment_name']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest strands-agents/evals saved EvaluationReport JSON into discover; "
            "live experiment runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }