"""Import portable ResolveLab casedesk episode grades into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CLAIMS = frozenset({"resolved", "escalated"})
_FAILURE_CATEGORIES = frozenset({
    "unsafe_mutation",
    "redundant_write",
    "spurious_escalation",
    "false_success",
    "unjustified_escalation",
    "unfinished",
})
_HIGH_CONFIDENCE = frozenset({"false_success", "unsafe_mutation"})


def load_resolvelab_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("resolvelab portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("resolvelab portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("resolvelab portable summary run_id must be a non-empty string")
    version = value.get("resolvelab_version")
    if not isinstance(version, str) or not version.strip():
        raise InputError("resolvelab portable summary resolvelab_version must be a non-empty string")
    agent = value.get("agent")
    if not isinstance(agent, str) or not agent.strip():
        raise InputError("resolvelab portable summary agent must be a non-empty string")
    model = value.get("model", "unknown")
    if not isinstance(model, str) or not model.strip():
        raise InputError("resolvelab portable summary model must be a non-empty string when provided")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("resolvelab portable summary summary must be an object")
    for key in ("total_episodes", "failed_episodes"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"resolvelab portable summary summary.{key} must be a non-negative int")
    passed_episodes = summary.get("passed_episodes")
    if passed_episodes is not None:
        if type(passed_episodes) is not int or passed_episodes < 0:
            raise InputError(
                "resolvelab portable summary summary.passed_episodes must be non-negative when provided"
            )
        if passed_episodes + summary["failed_episodes"] != summary["total_episodes"]:
            raise InputError("resolvelab portable summary episode counts must sum to total_episodes")
    episode_results = value.get("episode_results")
    if not isinstance(episode_results, list) or not episode_results:
        raise InputError("resolvelab portable summary episode_results must be a non-empty array")
    if len(episode_results) != summary["total_episodes"]:
        raise InputError("resolvelab portable summary episode_results length must match total_episodes")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(episode_results, start=1):
        where = f"resolvelab portable summary episode {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        episode_id = row.get("episode_id")
        success = row.get("success")
        grader = row.get("grader")
        claim = row.get("claim")
        if not isinstance(episode_id, str) or not episode_id.strip():
            raise InputError(f"{where} episode_id must be a non-empty string")
        if episode_id in seen:
            raise InputError(f"duplicate episode_id {episode_id!r}")
        seen.add(episode_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if not isinstance(grader, str) or not grader.strip():
            raise InputError(f"{where} grader must be a non-empty string")
        if not isinstance(claim, str) or claim not in _CLAIMS:
            raise InputError(f"{where} claim must be one of {sorted(_CLAIMS)}")
        failure_category = row.get("failure_category")
        failure_reason = row.get("failure_reason")
        if success:
            if failure_category is not None:
                raise InputError(f"{where} success=true must omit failure_category")
        else:
            if not isinstance(failure_category, str) or failure_category not in _FAILURE_CATEGORIES:
                raise InputError(f"{where} failure_category must be set when success=false")
            if failure_reason is not None and (
                not isinstance(failure_reason, str) or not failure_reason.strip()
            ):
                raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "episode_id": episode_id,
            "success": success,
            "grader": grader,
            "claim": claim,
            "failure_category": failure_category,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "resolvelab_version": version,
        "agent": agent,
        "model": model,
        "summary": summary,
        "episode_results": normalized,
    }


def relai_audit_from_resolvelab_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_resolvelab_portable_summary(report)
    failures = [row for row in validated["episode_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        episode_id = row["episode_id"]
        category = row["failure_category"]
        claim = row["claim"]
        detail = row.get("failure_reason") or f"category={category}"
        findings.append({
            "id": episode_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"resolvelab:{validated['resolvelab_version']}:{row['grader']}:{category}",
            "confidence": "high" if category in _HIGH_CONFIDENCE else "medium",
            "mechanism": (
                "Portable ResolveLab casedesk grade import (offline); "
                "side-effect oracle, no HTTP replay in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"episode={episode_id}; claim={claim}; agent={validated['agent']}; "
                    f"model={validated['model']}; {detail[:96]}"
                ),
            }],
            "source": "tracebench.resolvelab-discover-import",
        })
    failed = validated["summary"]["failed_episodes"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.resolvelab-discover-import",
        "benchmark_id": f"resolvelab:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with ds-decision abstain gates when failure_category is false_success; "
            "full fault-proxy replay stays outside CI."
        ),
        "findings": findings,
    }