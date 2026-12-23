"""Import portable ZenML Kitaru session-eval rollups into RELAI-shaped discover audits."""

from __future__ import annotations

import math
import re
from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SESSION_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def load_kitaru_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("kitaru portable eval summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("kitaru portable eval summary schema_version must be 1")
    run_id = value.get("run_id")
    workspace = value.get("workspace")
    session_id = value.get("session_id")
    harness = value.get("harness")
    model = value.get("model")
    for label, field in (
        ("run_id", run_id),
        ("workspace", workspace),
        ("session_id", session_id),
        ("harness", harness),
        ("model", model),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"kitaru portable eval summary {label} must be a non-empty string")
    if _SESSION_ID_RE.fullmatch(session_id.strip()) is None:
        raise InputError("kitaru portable eval summary session_id must be a UUID")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("kitaru portable eval summary summary must be an object")
    total = summary.get("total_evaluations")
    failed = summary.get("failed_evaluations")
    pass_rate_pct = summary.get("pass_rate_pct")
    if type(total) is not int or total < 1:
        raise InputError("kitaru portable eval summary summary.total_evaluations must be a positive int")
    if type(failed) is not int or failed < 0 or failed > total:
        raise InputError("kitaru portable eval summary summary.failed_evaluations must be in [0, total]")
    if type(pass_rate_pct) is not int or pass_rate_pct < 0 or pass_rate_pct > 100:
        raise InputError("kitaru portable eval summary summary.pass_rate_pct must be an int in [0, 100]")
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("kitaru portable eval summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"kitaru portable eval summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        evaluation_name = row.get("evaluation_name")
        passed = row.get("passed")
        explanation = row.get("explanation")
        if not isinstance(evaluation_name, str) or not evaluation_name.strip():
            raise InputError(f"{where} evaluation_name must be a non-empty string")
        if passed is not False:
            raise InputError(f"{where} passed must be false for failure rows")
        if not isinstance(explanation, str) or not explanation.strip():
            raise InputError(f"{where} explanation must be a non-empty string")
        score = row.get("score")
        if score is not None:
            if isinstance(score, bool) or not isinstance(score, (int, float)):
                raise InputError(f"{where} score must be a finite number when provided")
            if not math.isfinite(float(score)):
                raise InputError(f"{where} score must be a finite number when provided")
        failure_kind = row.get("failure_kind", "eval_fail")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "evaluation_name": evaluation_name.strip(),
            "passed": False,
            "score": score,
            "failure_kind": (failure_kind or "eval_fail").strip(),
            "explanation": explanation.strip(),
        })
    if failed > 0 and not failures:
        raise InputError("kitaru portable eval summary failures required when failed_evaluations > 0")
    return {
        "run_id": run_id.strip(),
        "workspace": workspace.strip(),
        "session_id": session_id.strip(),
        "harness": harness.strip(),
        "model": model.strip(),
        "summary": {
            "total_evaluations": total,
            "failed_evaluations": failed,
            "pass_rate_pct": pass_rate_pct,
        },
        "failures": failures,
    }


def relai_audit_from_kitaru_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_kitaru_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        name = failure["evaluation_name"]
        score_bit = ""
        if failure["score"] is not None:
            score_bit = f"; score={failure['score']}"
        findings.append({
            "id": f"kitaru_{name}"[:80],
            "kind": "risk",
            "pattern": f"kitaru:{failure['failure_kind']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable Kitaru EvaluatorResponse rollup; failed evaluations without "
                "running kitaru workers or session import in CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"evaluation={name}; kind={failure['failure_kind']}{score_bit}; "
                    f"{failure['explanation'][:120]}"
                ),
            }],
            "source": "tracebench.kitaru-discover-import",
        })
    gate_status = "pass" if summary["failed_evaluations"] == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.kitaru-discover-import",
        "benchmark_id": f"kitaru:{validated['run_id']}:{validated['session_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Map zenml-io/kitaru EvaluatorResponse rows to discover; full session JSONL import "
            "stays outside TraceBench CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }