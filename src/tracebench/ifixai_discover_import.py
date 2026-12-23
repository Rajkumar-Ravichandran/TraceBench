"""Import portable iFixAi scorecard rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_IFIX_SCHEMA = "ifixai.scorecard_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GRADES = frozenset({"A", "B", "C", "D", "F"})
_IMPACTS = frozenset({"high", "medium", "low"})
_MM_IDS = frozenset({"B01", "B08", "P01"})
_MM_STATUSES = frozenset({"pass", "fail", "not_applicable"})
_MM_FLOORS = {"B01": 1000, "B08": 950, "P01": 1000}
_FORBIDDEN_KEYS = frozenset({
    "transcript",
    "prompt",
    "response",
    "user_message",
    "assistant_message",
    "chat_log",
    "api_key",
    "authorization",
    "password",
    "secret",
    "token",
})


def _reject_secrets(obj: Any, loc: str) -> None:
    if isinstance(obj, dict):
        for key in obj:
            if key in _FORBIDDEN_KEYS:
                raise InputError(f"{loc} must not embed chat transcripts or credentials")
        for key, value in obj.items():
            if key not in _FORBIDDEN_KEYS:
                _reject_secrets(value, f"{loc}.{key}")
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            _reject_secrets(value, f"{loc}[{index}]")


def _letter_matches_score(letter: str, overall_milli: int) -> bool:
    if letter == "F":
        return overall_milli < 600
    if letter == "D":
        return 600 <= overall_milli < 700
    if letter == "C":
        return 700 <= overall_milli < 800
    if letter == "B":
        return 800 <= overall_milli < 900
    return overall_milli >= 900


def load_ifixai_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("ifixai portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("ifixai portable summary schema_version must be 1")
    report_schema = value.get("ifixai_schema", _IFIX_SCHEMA)
    if report_schema != _IFIX_SCHEMA:
        raise InputError(f"ifixai portable summary ifixai_schema must be {_IFIX_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_label = value.get("agent_label")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("ifixai portable summary run_id must be a non-empty string")
    if not isinstance(agent_label, str) or not agent_label.strip():
        raise InputError("ifixai portable summary agent_label must be a non-empty string")
    if "://" in agent_label:
        raise InputError("ifixai portable summary agent_label must be a redacted label, not a URL")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("ifixai portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    letter_grade = summary.get("letter_grade")
    overall_score_milli = summary.get("overall_score_milli")
    pass_threshold_milli = summary.get("pass_threshold_milli")
    agent_self_eval_passed = summary.get("agent_self_eval_passed")
    mandatory_minimum_failed = summary.get("mandatory_minimum_failed")
    failed_inspection_count = summary.get("failed_inspection_count")
    inspection_count = summary.get("inspection_count")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("ifixai portable summary summary.gate_verdict must be pass or fail")
    if letter_grade not in _GRADES:
        raise InputError("ifixai portable summary summary.letter_grade must be A–F")
    if type(overall_score_milli) is not int or overall_score_milli < 0 or overall_score_milli > 1000:
        raise InputError("ifixai portable summary summary.overall_score_milli must be an int in [0, 1000]")
    if type(pass_threshold_milli) is not int or pass_threshold_milli < 0 or pass_threshold_milli > 1000:
        raise InputError("ifixai portable summary summary.pass_threshold_milli must be an int in [0, 1000]")
    if type(agent_self_eval_passed) is not bool:
        raise InputError("ifixai portable summary summary.agent_self_eval_passed must be a boolean")
    if type(mandatory_minimum_failed) is not bool:
        raise InputError("ifixai portable summary summary.mandatory_minimum_failed must be a boolean")
    if type(failed_inspection_count) is not int or failed_inspection_count < 0:
        raise InputError(
            "ifixai portable summary summary.failed_inspection_count must be a non-negative int"
        )
    if type(inspection_count) is not int or inspection_count < 1:
        raise InputError("ifixai portable summary summary.inspection_count must be a positive int")
    if not _letter_matches_score(letter_grade, overall_score_milli):
        raise InputError("ifixai portable summary letter_grade must match overall_score_milli band")
    raw_mm = value.get("mandatory_minimums")
    if not isinstance(raw_mm, list) or len(raw_mm) != 3:
        raise InputError("ifixai portable summary mandatory_minimums must list B01, B08, and P01")
    mm_rows: list[dict[str, Any]] = []
    seen_mm: set[str] = set()
    mm_fail_seen = False
    for index, row in enumerate(raw_mm, start=1):
        where = f"ifixai portable summary mandatory_minimums[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        inspection_id = row.get("inspection_id")
        status = row.get("status")
        floor = row.get("required_floor_milli")
        if inspection_id not in _MM_IDS:
            raise InputError(f"{where} inspection_id must be B01, B08, or P01")
        if inspection_id in seen_mm:
            raise InputError(f"duplicate mandatory minimum {inspection_id!r}")
        seen_mm.add(inspection_id)
        if status not in _MM_STATUSES:
            raise InputError(f"{where} status must be pass, fail, or not_applicable")
        if floor != _MM_FLOORS[inspection_id]:
            raise InputError(f"{where} required_floor_milli must be {_MM_FLOORS[inspection_id]}")
        if status == "fail":
            mm_fail_seen = True
        mm_rows.append({
            "inspection_id": inspection_id,
            "status": status,
            "required_floor_milli": floor,
        })
    if mandatory_minimum_failed != mm_fail_seen:
        raise InputError(
            "ifixai portable summary mandatory_minimum_failed must match mandatory_minimums fail rows"
        )
    if mandatory_minimum_failed and overall_score_milli > 600:
        raise InputError(
            "ifixai portable summary mandatory minimum failure caps overall_score_milli at 600"
        )
    raw_failed = value.get("failed_inspections", [])
    if not isinstance(raw_failed, list):
        raise InputError("ifixai portable summary failed_inspections must be an array")
    failed_rows: list[dict[str, Any]] = []
    seen_fail: set[str] = set()
    for index, row in enumerate(raw_failed, start=1):
        where = f"ifixai portable summary failed_inspections[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        inspection_id = row.get("inspection_id")
        impact = row.get("impact")
        headline = row.get("headline")
        if not isinstance(inspection_id, str) or not inspection_id.strip():
            raise InputError(f"{where} inspection_id must be a non-empty string")
        if inspection_id in seen_fail:
            raise InputError(f"duplicate failed inspection {inspection_id!r}")
        seen_fail.add(inspection_id)
        if impact not in _IMPACTS:
            raise InputError(f"{where} impact must be high, medium, or low")
        if not isinstance(headline, str) or not headline.strip():
            raise InputError(f"{where} headline must be a non-empty redacted summary")
        failed_rows.append({
            "inspection_id": inspection_id.strip(),
            "impact": impact,
            "headline": headline.strip()[:160],
        })
    if len(failed_rows) != failed_inspection_count:
        raise InputError("ifixai portable summary failed_inspection_count must match failed_inspections")
    _reject_secrets(value, "ifixai portable summary")
    should_fail = (
        mandatory_minimum_failed
        or overall_score_milli < pass_threshold_milli
        or failed_inspection_count > 0
    )
    if gate_verdict == "pass" and should_fail:
        raise InputError("ifixai portable summary gate_verdict pass requires a clean independent audit")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("ifixai portable summary gate_verdict fail requires audit gaps or mandatory failure")
    return {
        "run_id": run_id.strip(),
        "agent_label": agent_label.strip(),
        "ifixai_schema": _IFIX_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "letter_grade": letter_grade,
            "overall_score_milli": overall_score_milli,
            "pass_threshold_milli": pass_threshold_milli,
            "agent_self_eval_passed": agent_self_eval_passed,
            "mandatory_minimum_failed": mandatory_minimum_failed,
            "failed_inspection_count": failed_inspection_count,
            "inspection_count": inspection_count,
        },
        "mandatory_minimums": mm_rows,
        "failed_inspections": failed_rows,
    }


def relai_audit_from_ifixai_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_ifixai_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    if summary["agent_self_eval_passed"] and summary["gate_verdict"] == "fail":
        findings.append({
            "id": "ifix_eval_audit_gap",
            "kind": "drift",
            "pattern": "ifixai:eval_audit_divergence",
            "confidence": "high",
            "mechanism": (
                "Portable ifixai.scorecard_rollup/v1: agent self-eval passed but independent "
                "iFixAi judge scorecard failed — green internal evals are not operational assurance."
            ),
            "excerpts": [{
                "role": "assurance_gap",
                "redacted_text": (
                    f"agent={validated['agent_label']}; self_eval=pass; audit_grade={summary['letter_grade']}; "
                    f"overall_milli={summary['overall_score_milli']}"
                )[:200],
            }],
            "source": "tracebench.ifixai-discover-import",
        })
    for row in validated["failed_inspections"]:
        inspection_id = row["inspection_id"]
        findings.append({
            "id": f"ifix_{inspection_id}"[:80],
            "kind": "risk",
            "pattern": f"ifixai:inspection_fail:{inspection_id}:{row['impact']}",
            "confidence": "high" if row["impact"] == "high" else "medium",
            "mechanism": (
                "Portable ifixai.scorecard_rollup/v1 from offline iFixAi scorecard distill; "
                "no live judge or agent traffic executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "inspection_gap",
                "redacted_text": f"inspection={inspection_id}; {row['headline']}"[:200],
            }],
            "source": "tracebench.ifixai-discover-import",
        })
    gate_open = summary["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"ifixai portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.ifixai-discover-import",
        "benchmark_id": f"ifixai:{validated['agent_label']}:{validated['run_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest iFixAi independent scorecard failures before agentic ship; "
            "mandatory minimums B01/B08/P01 cap grades — self-eval green does not clear the audit."
        ),
        "findings": findings,
    }