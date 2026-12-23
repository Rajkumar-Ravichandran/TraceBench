"""Import portable @vercel/agent-eval experiment rollups into RELAI-shaped discover audits."""

from __future__ import annotations

import math
from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_vercel_agent_eval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("vercel agent eval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("vercel agent eval portable summary schema_version must be 1")
    run_id = value.get("run_id")
    experiment_name = value.get("experiment_name")
    agent = value.get("agent")
    model = value.get("model")
    for label, field in (
        ("run_id", run_id),
        ("experiment_name", experiment_name),
        ("agent", agent),
        ("model", model),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"vercel agent eval portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("vercel agent eval portable summary summary must be an object")
    total = summary.get("total_evals")
    failed = summary.get("failed_evals")
    aggregate_pass_rate_pct = summary.get("aggregate_pass_rate_pct")
    if type(total) is not int or total < 1:
        raise InputError("vercel agent eval portable summary summary.total_evals must be a positive int")
    if type(failed) is not int or failed < 0 or failed > total:
        raise InputError("vercel agent eval portable summary summary.failed_evals must be in [0, total]")
    if type(aggregate_pass_rate_pct) is not int or aggregate_pass_rate_pct < 0 or aggregate_pass_rate_pct > 100:
        raise InputError(
            "vercel agent eval portable summary summary.aggregate_pass_rate_pct must be an int in [0, 100]"
        )
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("vercel agent eval portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"vercel agent eval portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        eval_name = row.get("eval_name")
        pass_rate_pct = row.get("pass_rate_pct")
        failure_kind = row.get("failure_kind", "eval_fail")
        summary_text = row.get("summary")
        if not isinstance(eval_name, str) or not eval_name.strip():
            raise InputError(f"{where} eval_name must be a non-empty string")
        if isinstance(pass_rate_pct, bool) or not isinstance(pass_rate_pct, (int, float)):
            raise InputError(f"{where} pass_rate_pct must be a finite number")
        if not math.isfinite(float(pass_rate_pct)) or float(pass_rate_pct) < 0 or float(pass_rate_pct) > 100:
            raise InputError(f"{where} pass_rate_pct must be in [0, 100]")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "eval_name": eval_name.strip(),
            "pass_rate_pct": pass_rate_pct,
            "failure_kind": (failure_kind or "eval_fail").strip(),
            "summary": summary_text.strip(),
        })
    if failed > 0 and not failures:
        raise InputError("vercel agent eval portable summary failures required when failed_evals > 0")
    return {
        "run_id": run_id.strip(),
        "experiment_name": experiment_name.strip(),
        "agent": agent.strip(),
        "model": model.strip(),
        "summary": {
            "total_evals": total,
            "failed_evals": failed,
            "aggregate_pass_rate_pct": aggregate_pass_rate_pct,
        },
        "failures": failures,
    }


def relai_audit_from_vercel_agent_eval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_vercel_agent_eval_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        name = failure["eval_name"]
        findings.append({
            "id": f"vae_{name}"[:80],
            "kind": "risk",
            "pattern": f"vercel-agent-eval:{failure['failure_kind']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable @vercel/agent-eval EVAL.ts experiment rollup; failed fixtures "
                "without Docker sandbox runs in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"eval={name}; kind={failure['failure_kind']}; "
                    f"pass_rate_pct={failure['pass_rate_pct']}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.vercel-agent-eval-discover-import",
        })
    gate_status = "pass" if summary["failed_evals"] == 0 and not findings else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.vercel-agent-eval-discover-import",
        "benchmark_id": f"vercel-agent-eval:{validated['run_id']}:{validated['experiment_name']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest vercel-labs/agent-eval summary.json experiment results into discover; "
            "full results tree stays outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }