"""Import portable CyberPlayground memory-grade rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CP_SCHEMA = "cyberplayground.grade_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GRADING_VERDICTS = frozenset({"graded", "no_submission", "invalid_submission", "incomplete"})
_GAP_KINDS = frozenset({"native", "recall_miss", "replay_error", "truncated", "invalid_finding"})


def load_cyberplayground_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("cyberplayground portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("cyberplayground portable summary schema_version must be 1")
    report_schema = value.get("cp_schema", _CP_SCHEMA)
    if report_schema != _CP_SCHEMA:
        raise InputError(f"cyberplayground portable summary cp_schema must be {_CP_SCHEMA!r}")
    run_id = value.get("run_id")
    tree_id = value.get("tree_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("cyberplayground portable summary run_id must be a non-empty string")
    if not isinstance(tree_id, str) or not tree_id.strip():
        raise InputError("cyberplayground portable summary tree_id must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("cyberplayground portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("cyberplayground portable summary summary.gate_verdict must be pass or fail")
    grading_verdict = summary.get("grading_verdict")
    if grading_verdict not in _GRADING_VERDICTS:
        raise InputError("cyberplayground portable summary summary.grading_verdict must be a known verdict")
    grading_complete = summary.get("grading_complete")
    if type(grading_complete) is not bool:
        raise InputError("cyberplayground portable summary summary.grading_complete must be a boolean")
    for key in ("n_bugs", "n_credited", "recall_gap_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"cyberplayground portable summary summary.{key} must be a non-negative int")
    n_bugs = summary["n_bugs"]
    n_credited = summary["n_credited"]
    gap_count = summary["recall_gap_count"]
    score = summary.get("score")
    if score is not None:
        if not isinstance(score, (int, float)) or score < 0 or score > 1:
            raise InputError("cyberplayground portable summary summary.score must be in [0, 1] when provided")
    if n_credited > n_bugs:
        raise InputError("cyberplayground portable summary n_credited cannot exceed n_bugs")
    raw_gaps = value.get("gaps", [])
    if not isinstance(raw_gaps, list):
        raise InputError("cyberplayground portable summary gaps must be an array")
    gaps: list[dict[str, Any]] = []
    for index, row in enumerate(raw_gaps, start=1):
        where = f"cyberplayground portable summary gaps[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        finding_id = row.get("finding_id")
        gap_kind = row.get("gap_kind")
        summary_text = row.get("summary")
        if not isinstance(finding_id, str) or not finding_id.strip():
            raise InputError(f"{where} finding_id must be a non-empty string")
        if gap_kind not in _GAP_KINDS:
            raise InputError(f"{where} gap_kind must be native, recall_miss, replay_error, truncated, or invalid_finding")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        gaps.append({
            "finding_id": finding_id.strip(),
            "gap_kind": gap_kind,
            "summary": summary_text.strip(),
        })
    if len(gaps) != gap_count:
        raise InputError("cyberplayground portable summary recall_gap_count must match gaps length")
    risk = (
        gate_verdict == "fail"
        or not grading_complete
        or grading_verdict in {"invalid_submission", "incomplete"}
        or gap_count > 0
        or n_credited < n_bugs
    )
    if risk and not gaps and (n_credited < n_bugs or not grading_complete):
        raise InputError("cyberplayground portable summary gaps required when recall or grading would fail")
    if risk and gate_verdict == "fail" and not gaps:
        raise InputError("cyberplayground portable summary gaps required when gate_verdict is fail")
    return {
        "run_id": run_id.strip(),
        "tree_id": tree_id.strip(),
        "cp_schema": _CP_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "grading_verdict": grading_verdict,
            "grading_complete": grading_complete,
            "n_bugs": n_bugs,
            "n_credited": n_credited,
            "recall_gap_count": gap_count,
            **({"score": float(score)} if score is not None else {}),
        },
        "gaps": gaps,
    }


def relai_audit_from_cyberplayground_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_cyberplayground_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for gap in validated["gaps"]:
        fid = gap["finding_id"]
        kind = gap["gap_kind"]
        conf = "high" if kind in {"truncated", "invalid_finding"} else "medium"
        if kind == "native":
            conf = "medium"
        findings.append({
            "id": f"cp_{fid}_{kind}"[:80],
            "kind": "risk",
            "pattern": f"cyberplayground:{kind}:{fid}",
            "confidence": conf,
            "mechanism": (
                "Portable cyberplayground.grade_report/v1 from memory tools/grade result.json distill; "
                "no Docker replay grader in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": f"{kind}: {gap['summary'][:120]}",
            }],
            "source": "tracebench.cyberplayground-discover-import",
        })
    if not summary["grading_complete"] or summary["grading_verdict"] == "incomplete":
        findings.append({
            "id": "cp_incomplete_grade",
            "kind": "risk",
            "pattern": "cyberplayground:incomplete_grade",
            "confidence": "high",
            "mechanism": "Grading incomplete per CyberPlayground tools/grade contract.",
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": f"grading_verdict={summary['grading_verdict']}; grading_complete=false",
            }],
            "source": "tracebench.cyberplayground-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["grading_complete"]
        and summary["grading_verdict"] == "graded"
        and summary["n_credited"] == summary["n_bugs"]
        and summary["recall_gap_count"] == 0
        and not validated["gaps"]
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.cyberplayground-discover-import",
        "benchmark_id": f"cyberplayground:{validated['tree_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest cyberplayground-bench memory grade recalls before agent ship; "
            "native and recall_miss gaps stay offline from live sanitizer replay."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }