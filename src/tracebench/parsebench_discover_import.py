"""Import portable ParseBench 2 next-score rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_V2_DIMENSIONS = frozenset({"text", "formatting", "tables", "charts", "layout", "forms"})


def load_parsebench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("parsebench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("parsebench portable summary schema_version must be 1")
    run_id = value.get("run_id")
    pipeline_name = value.get("pipeline_name")
    for label, field in (("run_id", run_id), ("pipeline_name", pipeline_name)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"parsebench portable summary {label} must be a non-empty string")
    board = value.get("board", "v2")
    if not isinstance(board, str) or not board.strip():
        raise InputError("parsebench portable summary board must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("parsebench portable summary summary must be an object")
    next_score_pct = summary.get("next_score_pct")
    failed_dimensions = summary.get("failed_dimensions")
    total_dimensions = summary.get("total_dimensions")
    if type(next_score_pct) is not int or next_score_pct < 0 or next_score_pct > 100:
        raise InputError("parsebench portable summary summary.next_score_pct must be an int in [0, 100]")
    if type(failed_dimensions) is not int or failed_dimensions < 0:
        raise InputError("parsebench portable summary summary.failed_dimensions must be a non-negative int")
    if type(total_dimensions) is not int or total_dimensions < 1:
        raise InputError("parsebench portable summary summary.total_dimensions must be a positive int")
    if failed_dimensions > total_dimensions:
        raise InputError("parsebench portable summary summary.failed_dimensions must be <= total_dimensions")
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("parsebench portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"parsebench portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        dimension = row.get("dimension")
        score_pct = row.get("score_pct")
        summary_text = row.get("summary")
        if not isinstance(dimension, str) or dimension.strip() not in _V2_DIMENSIONS:
            raise InputError(f"{where} dimension must be one of {sorted(_V2_DIMENSIONS)}")
        if type(score_pct) is not int or score_pct < 0 or score_pct > 100:
            raise InputError(f"{where} score_pct must be an int in [0, 100]")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failure_kind = row.get("failure_kind", "dimension_below_threshold")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "dimension": dimension.strip(),
            "score_pct": score_pct,
            "failure_kind": (failure_kind or "dimension_below_threshold").strip(),
            "summary": summary_text.strip(),
        })
    if failed_dimensions > 0 and not failures:
        raise InputError("parsebench portable summary failures required when failed_dimensions > 0")
    return {
        "run_id": run_id.strip(),
        "pipeline_name": pipeline_name.strip(),
        "board": board.strip(),
        "summary": {
            "next_score_pct": next_score_pct,
            "failed_dimensions": failed_dimensions,
            "total_dimensions": total_dimensions,
        },
        "failures": failures,
    }


def relai_audit_from_parsebench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_parsebench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        dim = failure["dimension"]
        findings.append({
            "id": f"pb_{dim}"[:80],
            "kind": "risk",
            "pattern": f"parsebench:{failure['failure_kind']}:{dim}",
            "confidence": "high",
            "mechanism": (
                "Portable ParseBench 2 _next_score dimension rollup; weak PDF parse "
                "dimensions without running full evaluation pipeline in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"dimension={dim}; score_pct={failure['score_pct']}; "
                    f"kind={failure['failure_kind']}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.parsebench-discover-import",
        })
    gate_status = "pass" if summary["failed_dimensions"] == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.parsebench-discover-import",
        "benchmark_id": (
            f"parsebench:{validated['run_id']}:{validated['pipeline_name']}:{validated['board']}"
        ),
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest run-llama/ParseBench _next_score.json six-dimension rollup into discover; "
            "full inference/eval runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }