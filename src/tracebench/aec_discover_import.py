"""Import portable Agent Eval Contract bundles into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SUCCESS = frozenset({"success", "passed", "ok"})
_FAILURE_TYPES_KNOWN = frozenset({
    "verification_gap",
    "tool_misuse",
    "regression",
    "hallucination",
    "timeout",
    "policy_violation",
    "other",
})


def load_aec_portable_bundle(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agent eval contract portable bundle must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agent eval contract portable bundle schema_version must be 1")
    bundle_id = value.get("bundle_id")
    if not isinstance(bundle_id, str) or not bundle_id.strip():
        raise InputError("agent eval contract portable bundle bundle_id must be a non-empty string")
    eval_run = value.get("eval_run")
    if not isinstance(eval_run, dict):
        raise InputError("agent eval contract portable bundle eval_run must be an object")
    run_id = eval_run.get("run_id")
    task_id = eval_run.get("task_id")
    harness = eval_run.get("harness")
    model = eval_run.get("model")
    final_status = eval_run.get("final_status")
    for label, field in (
        ("run_id", run_id),
        ("task_id", task_id),
        ("harness", harness),
        ("model", model),
        ("final_status", final_status),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"agent eval contract portable bundle eval_run.{label} must be a non-empty string")
    raw_failures = value.get("eval_failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("agent eval contract portable bundle eval_failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"agent eval contract portable bundle eval_failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        failure_id = row.get("failure_id")
        summary = row.get("summary")
        if not isinstance(failure_id, str) or not failure_id.strip():
            raise InputError(f"{where} failure_id must be a non-empty string")
        if not isinstance(summary, str) or not summary.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failure_types = row.get("failure_types", [])
        if not isinstance(failure_types, list) or not failure_types:
            raise InputError(f"{where} failure_types must be a non-empty array")
        normalized_types: list[str] = []
        for ft in failure_types:
            if not isinstance(ft, str) or not ft.strip():
                raise InputError(f"{where} failure_types entries must be non-empty strings")
            normalized_types.append(ft.strip())
        failures.append({
            "failure_id": failure_id,
            "failure_types": normalized_types,
            "summary": summary.strip(),
        })
    return {
        "bundle_id": bundle_id.strip(),
        "eval_run": {
            "run_id": run_id.strip(),
            "task_id": task_id.strip(),
            "harness": harness.strip(),
            "model": model.strip(),
            "final_status": final_status.strip().lower(),
        },
        "eval_failures": failures,
    }


def relai_audit_from_aec_bundle(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_aec_portable_bundle(report)
    run = validated["eval_run"]
    findings: list[dict[str, Any]] = []
    for failure in validated["eval_failures"]:
        types = failure["failure_types"]
        primary = types[0]
        confidence = "high" if primary in _FAILURE_TYPES_KNOWN else "medium"
        findings.append({
            "id": f"aec_{failure['failure_id']}"[:80],
            "kind": "risk",
            "pattern": f"aec:{primary}:{run['task_id']}",
            "confidence": confidence,
            "mechanism": (
                "Portable Agent Eval Contract bundle import; typed eval failure outside CI harness execution."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"failure_id={failure['failure_id']}; types={','.join(types)}; "
                    f"{failure['summary'][:120]}"
                ),
            }],
            "source": "tracebench.aec-discover-import",
        })
    status = run["final_status"]
    if status not in _SUCCESS and not findings:
        findings.append({
            "id": f"aec_run_{run['run_id']}"[:80],
            "kind": "risk",
            "pattern": f"aec:run-status:{run['task_id']}",
            "confidence": "medium",
            "mechanism": "Eval run final_status is not success and no typed failures were attached.",
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"run_id={run['run_id']}; final_status={status}; harness={run['harness']}; model={run['model']}"
                ),
            }],
            "source": "tracebench.aec-discover-import",
        })
    elif status not in _SUCCESS and findings:
        findings[0]["confidence"] = "high"
    findings = findings[:_MAX_FINDINGS]
    gate_status = "pass" if status in _SUCCESS and not validated["eval_failures"] else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.aec-discover-import",
        "benchmark_id": f"aec:{validated['bundle_id']}:{run['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Map jakyeamos/agent-eval-contract portable eval_run + eval_failures to discover; runner stays outside CI."
        ),
        "findings": findings,
    }