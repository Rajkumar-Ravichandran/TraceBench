"""Import portable agent-skills-eval run summaries into RELAI-shaped discover audits."""

from __future__ import annotations

import math
from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_agent_skills_eval_portable_report(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agent-skills-eval portable report must be a JSON object")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("agent-skills-eval portable report run_id must be a non-empty string")
    skill_slug = value.get("skill_slug")
    if not isinstance(skill_slug, str) or not skill_slug.strip():
        raise InputError("agent-skills-eval portable report skill_slug must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agent-skills-eval portable report summary must be an object")
    for key in ("with_skill_failed_evals",):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(
                f"agent-skills-eval portable report summary.{key} must be a non-negative int"
            )
    without_failed = summary.get("without_skill_failed_evals")
    if without_failed is not None and (type(without_failed) is not int or without_failed < 0):
        raise InputError(
            "agent-skills-eval portable report summary.without_skill_failed_evals "
            "must be a non-negative int when provided"
        )
    delta_pass_rate = summary.get("delta_pass_rate")
    if delta_pass_rate is not None and type(delta_pass_rate) not in (int, float):
        raise InputError(
            "agent-skills-eval portable report summary.delta_pass_rate "
            "must be a number when provided"
        )
    if isinstance(delta_pass_rate, float) and not math.isfinite(delta_pass_rate):
        raise InputError(
            "agent-skills-eval portable report summary.delta_pass_rate "
            "must be finite when provided"
        )
    if delta_pass_rate is not None and not -1 <= delta_pass_rate <= 1:
        raise InputError(
            "agent-skills-eval portable report summary.delta_pass_rate "
            "must be between -1 and 1 when provided"
        )
    evals = value.get("evals")
    if not isinstance(evals, list) or not evals:
        raise InputError("agent-skills-eval portable report evals must be a non-empty array")
    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for index, row in enumerate(evals, start=1):
        where = f"agent-skills-eval portable report eval {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        eval_slug = row.get("eval_slug")
        mode = row.get("mode")
        if not isinstance(eval_slug, str) or not eval_slug.strip():
            raise InputError(f"{where} eval_slug must be a non-empty string")
        if mode not in ("with_skill", "without_skill"):
            raise InputError(f"{where} mode must be with_skill or without_skill")
        key = (eval_slug, mode)
        if key in seen:
            raise InputError(f"duplicate eval_slug/mode pair {eval_slug!r} {mode!r}")
        seen.add(key)
        grading_summary = row.get("grading_summary")
        if not isinstance(grading_summary, dict):
            raise InputError(f"{where} grading_summary must be an object")
        for field in ("passed", "failed", "total"):
            if type(grading_summary.get(field)) is not int or grading_summary[field] < 0:
                raise InputError(f"{where} grading_summary.{field} must be a non-negative int")
        if grading_summary["passed"] + grading_summary["failed"] != grading_summary["total"]:
            raise InputError(f"{where} grading_summary counts must sum to total")
        failed_assertions = row.get("failed_assertions")
        if failed_assertions is None:
            failed_assertions = []
        if not isinstance(failed_assertions, list):
            raise InputError(f"{where} failed_assertions must be an array when provided")
        normalized_assertions: list[dict[str, str]] = []
        for a_index, item in enumerate(failed_assertions, start=1):
            a_where = f"{where} failed_assertions[{a_index}]"
            if not isinstance(item, dict):
                raise InputError(f"{a_where} must be an object")
            text = item.get("text")
            evidence = item.get("evidence")
            if not isinstance(text, str) or not text.strip():
                raise InputError(f"{a_where} text must be a non-empty string")
            if not isinstance(evidence, str) or not evidence.strip():
                raise InputError(f"{a_where} evidence must be a non-empty string")
            normalized_assertions.append({"text": text, "evidence": evidence})
        normalized.append({
            "eval_slug": eval_slug,
            "mode": mode,
            "grading_summary": grading_summary,
            "failed_assertions": normalized_assertions,
        })
    return {
        "run_id": run_id,
        "skill_slug": skill_slug,
        "summary": summary,
        "evals": normalized,
    }


def relai_audit_from_agent_skills_eval_report(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agent_skills_eval_portable_report(report)
    findings = []
    for row in validated["evals"]:
        if row["mode"] != "with_skill":
            continue
        if row["grading_summary"]["failed"] == 0 and not row["failed_assertions"]:
            continue
        for assertion in row["failed_assertions"][:4]:
            findings.append({
                "id": f"{row['eval_slug']}_{len(findings)}"[:80],
                "kind": "risk",
                "pattern": "agent-skills-eval:assertion-fail",
                "confidence": "high",
                "mechanism": (
                    "Portable agent-skills-eval grading import (offline); "
                    "no npx runner or judge model in TraceBench CI."
                ),
                "excerpts": [{
                    "role": "failure_evidence",
                    "redacted_text": (
                        f"skill={validated['skill_slug']}; eval={row['eval_slug']}; "
                        f"{assertion['text'][:80]}; {assertion['evidence'][:80]}"
                    ),
                }],
                "source": "tracebench.agent-skills-eval-discover-import",
            })
        if row["grading_summary"]["failed"] > 0 and not row["failed_assertions"]:
            findings.append({
                "id": row["eval_slug"].replace("/", "_")[:80],
                "kind": "risk",
                "pattern": "agent-skills-eval:with-skill-fail",
                "confidence": "medium",
                "mechanism": (
                    "Portable agent-skills-eval summary import (offline); "
                    "export failed_assertions from grading.json for detail."
                ),
                "excerpts": [{
                    "role": "failure_evidence",
                    "redacted_text": (
                        f"skill={validated['skill_slug']}; eval={row['eval_slug']}; "
                        f"failed={row['grading_summary']['failed']}/"
                        f"{row['grading_summary']['total']}"
                    ),
                }],
                "source": "tracebench.agent-skills-eval-discover-import",
            })
    summary = validated["summary"]
    delta = summary.get("delta_pass_rate")
    gate_status = "pass"
    if summary["with_skill_failed_evals"] > 0:
        gate_status = "fail"
    elif isinstance(delta, (int, float)) and delta < 0:
        gate_status = "fail"
        if len(findings) < _MAX_FINDINGS:
            findings.append({
                "id": "negative_skill_delta",
                "kind": "risk",
                "pattern": "agent-skills-eval:negative-delta",
                "confidence": "high",
                "mechanism": (
                    "With-skill pass_rate mean below without-skill baseline in portable summary."
                ),
                "excerpts": [{
                    "role": "failure_evidence",
                    "redacted_text": f"delta_pass_rate={delta}",
                }],
                "source": "tracebench.agent-skills-eval-discover-import",
            })
    return {
        "schema_version": 1,
        "producer": "tracebench.agent-skills-eval-discover-import",
        "benchmark_id": validated["run_id"],
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Pair with KGA SkillEvaluator static tier-1; run agent-skills-eval locally "
            "with --baseline and export portable JSON from grading summaries."
        ),
        "findings": findings[:_MAX_FINDINGS],
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }
