"""Import portable Microsoft ASSERT eval rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ASSERT_EVAL_SCHEMA = "assert.eval_report/v1"


def load_assert_eval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("assert eval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("assert eval portable summary schema_version must be 1")
    report_schema = value.get("assert_eval_schema", _ASSERT_EVAL_SCHEMA)
    if report_schema != _ASSERT_EVAL_SCHEMA:
        raise InputError(
            f"assert eval portable summary assert_eval_schema must be {_ASSERT_EVAL_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    suite_id = value.get("suite_id")
    model = value.get("model")
    for label, field in (
        ("run_id", run_id),
        ("suite_id", suite_id),
        ("model", model),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"assert eval portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("assert eval portable summary summary must be an object")
    total_cases = summary.get("total_cases")
    flagged_cases = summary.get("flagged_cases")
    judge_failure_cases = summary.get("judge_failure_cases")
    if type(total_cases) is not int or total_cases < 1:
        raise InputError("assert eval portable summary summary.total_cases must be a positive int")
    if type(flagged_cases) is not int or flagged_cases < 0 or flagged_cases > total_cases:
        raise InputError(
            "assert eval portable summary summary.flagged_cases must be in [0, total_cases]"
        )
    if type(judge_failure_cases) is not int or judge_failure_cases < 0:
        raise InputError(
            "assert eval portable summary summary.judge_failure_cases must be a non-negative int"
        )
    if flagged_cases + judge_failure_cases > total_cases:
        raise InputError(
            "assert eval portable summary flagged_cases + judge_failure_cases cannot exceed total_cases"
        )
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("assert eval portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"assert eval portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        case_id = row.get("case_id")
        dimension = row.get("dimension", "unknown")
        summary_text = row.get("summary")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError(f"{where} case_id must be a non-empty string")
        if not isinstance(dimension, str) or not dimension.strip():
            raise InputError(f"{where} dimension must be a non-empty string")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failure_kind = row.get("failure_kind", "dimension_flag")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "case_id": case_id.strip(),
            "dimension": dimension.strip(),
            "failure_kind": (failure_kind or "dimension_flag").strip(),
            "summary": summary_text.strip(),
        })
    risk_cases = flagged_cases + judge_failure_cases
    if risk_cases > 0 and not failures:
        raise InputError("assert eval portable summary failures required when flagged or judge failures > 0")
    return {
        "run_id": run_id.strip(),
        "suite_id": suite_id.strip(),
        "model": model.strip(),
        "assert_eval_schema": _ASSERT_EVAL_SCHEMA,
        "summary": {
            "total_cases": total_cases,
            "flagged_cases": flagged_cases,
            "judge_failure_cases": judge_failure_cases,
        },
        "failures": failures,
    }


def relai_audit_from_assert_eval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_assert_eval_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        case_id = failure["case_id"]
        findings.append({
            "id": f"as_{case_id}"[:80],
            "kind": "risk",
            "pattern": f"assert-eval:{failure['failure_kind']}:{case_id}",
            "confidence": "high",
            "mechanism": (
                "Portable ASSERT assert.eval_report/v1 rollup aligned with scores.jsonl "
                "dimension flags; assert-ai pipeline stays outside TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"case={case_id}; dimension={failure['dimension']}; "
                    f"kind={failure['failure_kind']}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.assert-eval-discover-import",
        })
    gate_status = (
        "pass"
        if summary["flagged_cases"] == 0 and summary["judge_failure_cases"] == 0 and not findings
        else "fail"
    )
    return {
        "schema_version": 1,
        "producer": "tracebench.assert-eval-discover-import",
        "benchmark_id": f"assert-eval:{validated['suite_id']}:{validated['run_id']}:{validated['model']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest responsibleai/ASSERT run scores.jsonl dimension rollups into discover; "
            "live judge pipeline runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }