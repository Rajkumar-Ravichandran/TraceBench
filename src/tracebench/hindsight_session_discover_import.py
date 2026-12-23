"""Import portable Hindsight session-gate rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_HINDSIGHT_SESSION_SCHEMA = "hindsight.session_gate/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_FEEDBACK_VERDICTS = frozenset({"used", "known", "all_clear", "outdated"})


def load_hindsight_session_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("hindsight session portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("hindsight session portable summary schema_version must be 1")
    session_schema = value.get("hindsight_session_schema", _HINDSIGHT_SESSION_SCHEMA)
    if session_schema != _HINDSIGHT_SESSION_SCHEMA:
        raise InputError(
            f"hindsight session portable summary hindsight_session_schema must be "
            f"{_HINDSIGHT_SESSION_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    session_id = value.get("session_id")
    for label, field in (("run_id", run_id), ("session_id", session_id)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"hindsight session portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("hindsight session portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    thought_count = summary.get("thought_count")
    outdated_count = summary.get("outdated_count")
    used_count = summary.get("used_count")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("hindsight session portable summary summary.gate_verdict must be pass or fail")
    for key in ("thought_count", "outdated_count", "used_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"hindsight session portable summary summary.{key} must be a non-negative int")
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("hindsight session portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"hindsight session portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        thought_seq = row.get("thought_seq")
        verdict = row.get("verdict")
        summary_text = row.get("summary")
        if type(thought_seq) is not int or thought_seq < 1:
            raise InputError(f"{where} thought_seq must be a positive int")
        if verdict not in _FEEDBACK_VERDICTS:
            raise InputError(f"{where} verdict must be one of {sorted(_FEEDBACK_VERDICTS)}")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "thought_seq": thought_seq,
            "verdict": verdict,
            "summary": summary_text.strip(),
        })
    risk = gate_verdict == "fail" or outdated_count > 0
    if risk and not failures:
        raise InputError("hindsight session portable summary failures required when gate would fail")
    if gate_verdict == "pass" and outdated_count > 0:
        raise InputError("hindsight session portable summary gate_verdict pass incompatible with outdated_count")
    return {
        "run_id": run_id.strip(),
        "session_id": session_id.strip(),
        "hindsight_session_schema": _HINDSIGHT_SESSION_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "thought_count": thought_count,
            "outdated_count": outdated_count,
            "used_count": used_count,
        },
        "failures": failures,
    }


def relai_audit_from_hindsight_session_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_hindsight_session_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        seq = failure["thought_seq"]
        findings.append({
            "id": f"hs_{seq}"[:80],
            "kind": "risk",
            "pattern": f"hindsight-session:{failure['verdict']}:thought-{seq}",
            "confidence": "high" if failure["verdict"] == "outdated" else "medium",
            "mechanism": (
                "Portable hindsight.session_gate/v1 rollup from session detail exports; "
                "agent-reported thought feedback without running a Hindsight server in CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"thought_seq={seq}; verdict={failure['verdict']}; "
                    f"{failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.hindsight-session-discover-import",
        })
    gate_open = summary["gate_verdict"] == "pass" and summary["outdated_count"] == 0 and not findings
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.hindsight-session-discover-import",
        "benchmark_id": f"hindsight-session:{validated['session_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest hindsightai/hindsight session detail thought feedback into discover; "
            "local session exports stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }