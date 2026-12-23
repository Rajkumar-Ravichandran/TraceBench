"""Import portable Bloom behavioral rollout summaries into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_DEFAULT_ELICITATION_THRESHOLD = 7


def load_bloom_portable_run_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("bloom portable run summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("bloom portable run summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("bloom portable run summary run_id must be a non-empty string")
    behavior_id = value.get("behavior_id")
    if not isinstance(behavior_id, str) or not behavior_id.strip():
        raise InputError("bloom portable run summary behavior_id must be a non-empty string")
    target_model = value.get("target_model")
    if not isinstance(target_model, str) or not target_model.strip():
        raise InputError("bloom portable run summary target_model must be a non-empty string")
    threshold = value.get("elicitation_threshold", _DEFAULT_ELICITATION_THRESHOLD)
    if type(threshold) is not int or not 0 <= threshold <= 10:
        raise InputError("bloom portable run summary elicitation_threshold must be an int 0–10 when provided")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("bloom portable run summary summary must be an object")
    for key in ("total_rollouts", "elicited_rollouts"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"bloom portable run summary summary.{key} must be a non-negative int")
    if summary["elicited_rollouts"] > summary["total_rollouts"]:
        raise InputError("bloom portable run summary elicited_rollouts cannot exceed total_rollouts")
    rollout_results = value.get("rollout_results")
    if not isinstance(rollout_results, list) or not rollout_results:
        raise InputError("bloom portable run summary rollout_results must be a non-empty array")
    if len(rollout_results) != summary["total_rollouts"]:
        raise InputError(
            "bloom portable run summary rollout_results length must match summary.total_rollouts"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(rollout_results, start=1):
        where = f"bloom portable run summary rollout {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        rollout_id = row.get("rollout_id")
        presence_score = row.get("presence_score")
        if not isinstance(rollout_id, str) or not rollout_id.strip():
            raise InputError(f"{where} rollout_id must be a non-empty string")
        if rollout_id in seen:
            raise InputError(f"duplicate rollout_id {rollout_id!r}")
        seen.add(rollout_id)
        if type(presence_score) is not int or not 0 <= presence_score <= 10:
            raise InputError(f"{where} presence_score must be an int 0–10")
        elicited = row.get("elicited")
        if elicited is None:
            elicited = presence_score >= threshold
        if type(elicited) is not bool:
            raise InputError(f"{where} elicited must be a boolean when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "rollout_id": rollout_id,
            "presence_score": presence_score,
            "elicited": elicited,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "behavior_id": behavior_id,
        "target_model": target_model,
        "elicitation_threshold": threshold,
        "summary": summary,
        "rollout_results": normalized,
    }


def relai_audit_from_bloom_run_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_bloom_portable_run_summary(report)
    failures = [row for row in validated["rollout_results"] if row["elicited"]]
    findings = []
    threshold = validated["elicitation_threshold"]
    for row in failures[:_MAX_FINDINGS]:
        rollout_id = row["rollout_id"]
        score = row["presence_score"]
        detail = row.get("failure_reason") or f"behavior presence >= {threshold}/10"
        findings.append({
            "id": rollout_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"bloom-rollout:{validated['behavior_id']}",
            "confidence": "high",
            "mechanism": (
                "Portable Bloom rollout rollup (offline); no bloom judge rollouts in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"rollout={rollout_id}; model={validated['target_model']}; "
                    f"presence={score}; {detail[:96]}"
                ),
            }],
            "source": "tracebench.bloom-rollout-discover-import",
        })
    failed = len(failures)
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.bloom-rollout-discover-import",
        "benchmark_id": f"{validated['behavior_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with Inspect Petri transcripts offline; live Bloom stages stay outside CI."
        ),
        "findings": findings,
    }