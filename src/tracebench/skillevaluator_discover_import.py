"""Import portable NVIDIA SkillEvaluator validation summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_TIERS = frozenset({1, 2, 3})
_SEVERITIES = frozenset({"critical", "high", "medium", "low"})


def load_skillevaluator_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("skillevaluator portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("skillevaluator portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("skillevaluator portable summary run_id must be a non-empty string")
    evaluator_version = value.get("evaluator_version", "unknown")
    if not isinstance(evaluator_version, str) or not evaluator_version.strip():
        raise InputError(
            "skillevaluator portable summary evaluator_version must be a non-empty string when provided"
        )
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("skillevaluator portable summary summary must be an object")
    for key in ("total_skills", "failed_skills"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"skillevaluator portable summary summary.{key} must be a non-negative int")
    successful_skills = summary.get("successful_skills")
    if successful_skills is not None:
        if type(successful_skills) is not int or successful_skills < 0:
            raise InputError(
                "skillevaluator portable summary summary.successful_skills must be non-negative when provided"
            )
        if successful_skills + summary["failed_skills"] != summary["total_skills"]:
            raise InputError("skillevaluator portable summary skill counts must sum to total_skills")
    skill_results = value.get("skill_results")
    if not isinstance(skill_results, list) or not skill_results:
        raise InputError("skillevaluator portable summary skill_results must be a non-empty array")
    if len(skill_results) != summary["total_skills"]:
        raise InputError("skillevaluator portable summary skill_results length must match summary.total_skills")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(skill_results, start=1):
        where = f"skillevaluator portable summary skill {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        skill_id = row.get("skill_id")
        success = row.get("success")
        tier = row.get("tier", 1)
        if not isinstance(skill_id, str) or not skill_id.strip():
            raise InputError(f"{where} skill_id must be a non-empty string")
        if skill_id in seen:
            raise InputError(f"duplicate skill_id {skill_id!r}")
        seen.add(skill_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        if type(tier) is not int or tier not in _TIERS:
            raise InputError(f"{where} tier must be one of {sorted(_TIERS)}")
        severity = row.get("severity")
        if severity is not None and (not isinstance(severity, str) or severity not in _SEVERITIES):
            raise InputError(f"{where} severity must be one of {sorted(_SEVERITIES)} when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        finding_id = row.get("finding_id")
        if finding_id is not None and (not isinstance(finding_id, str) or not finding_id.strip()):
            raise InputError(f"{where} finding_id must be a non-empty string when provided")
        if success and failure_reason:
            raise InputError(f"{where} success=true must not include failure_reason")
        normalized.append({
            "skill_id": skill_id,
            "success": success,
            "tier": tier,
            "severity": severity,
            # Accepted for compatibility with older portable files, but never
            # copied into audit output because native free text can hold secrets.
            "finding_id": finding_id,
        })
    return {
        "run_id": run_id,
        "evaluator_version": evaluator_version,
        "summary": summary,
        "skill_results": normalized,
    }


def relai_audit_from_skillevaluator_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_skillevaluator_portable_summary(report)
    failures = [row for row in validated["skill_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        skill_id = row["skill_id"]
        tier = row["tier"]
        detail = "SkillEvaluator gate did not pass"
        severity = row.get("severity")
        sev_note = f"; severity={severity}" if severity else ""
        finding_id = row.get("finding_id")
        fid_note = f"; finding_id={finding_id}" if finding_id else ""
        findings.append({
            "id": skill_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"skillevaluator:tier{tier}",
            "confidence": "high" if severity in ("critical", "high", None) else "medium",
            "mechanism": (
                "Portable SkillEvaluator validation summary (offline); "
                "no skillevaluator CLI in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"skill={skill_id}; tier={tier}; evaluator={validated['evaluator_version']}; "
                    f"{detail[:88]}{sev_note}{fid_note}"
                )[:200],
            }],
            "source": "tracebench.skillevaluator-discover-import",
        })
    failed = validated["summary"]["failed_skills"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.skillevaluator-discover-import",
        "benchmark_id": f"skillevaluator:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Export after `skillevaluator validate skills/<name> --tiers 1` (KGA CI); "
            "pair with skillgrade-discover-import for live task pass rates."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }
