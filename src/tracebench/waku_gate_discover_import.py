"""Import portable Waku release-gate rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_WAKU_GATE_SCHEMA = "waku.release_gate/v1"
_DETERMINISTIC_VERDICTS = frozenset({"pass", "fail"})
_JUDGE_VERDICTS = frozenset({"pass", "fail", "skipped", "not_run"})


def load_waku_gate_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("waku gate portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("waku gate portable summary schema_version must be 1")
    report_schema = value.get("waku_gate_schema", _WAKU_GATE_SCHEMA)
    if report_schema != _WAKU_GATE_SCHEMA:
        raise InputError(
            f"waku gate portable summary waku_gate_schema must be {_WAKU_GATE_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    project = value.get("project")
    for label, field in (("run_id", run_id), ("project", project)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"waku gate portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("waku gate portable summary summary must be an object")
    deterministic_verdict = summary.get("deterministic_verdict")
    judge_verdict = summary.get("judge_verdict")
    deterministic_failed = summary.get("deterministic_failed")
    deterministic_passed = summary.get("deterministic_passed")
    if deterministic_verdict not in _DETERMINISTIC_VERDICTS:
        raise InputError(
            "waku gate portable summary summary.deterministic_verdict must be pass or fail"
        )
    if judge_verdict not in _JUDGE_VERDICTS:
        raise InputError(
            "waku gate portable summary summary.judge_verdict must be "
            "pass, fail, skipped, or not_run"
        )
    if type(deterministic_failed) is not int or deterministic_failed < 0:
        raise InputError(
            "waku gate portable summary summary.deterministic_failed must be a non-negative int"
        )
    if type(deterministic_passed) is not int or deterministic_passed < 0:
        raise InputError(
            "waku gate portable summary summary.deterministic_passed must be a non-negative int"
        )
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("waku gate portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"waku gate portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        suite = row.get("suite", "deterministic")
        case_id = row.get("case_id")
        summary_text = row.get("summary")
        if not isinstance(suite, str) or not suite.strip():
            raise InputError(f"{where} suite must be a non-empty string")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError(f"{where} case_id must be a non-empty string")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failure_kind = row.get("failure_kind", "gate_fail")
        if failure_kind is not None and (not isinstance(failure_kind, str) or not failure_kind.strip()):
            raise InputError(f"{where} failure_kind must be a non-empty string when provided")
        failures.append({
            "suite": suite.strip(),
            "case_id": case_id.strip(),
            "failure_kind": (failure_kind or "gate_fail").strip(),
            "summary": summary_text.strip(),
        })
    risk = (
        deterministic_verdict == "fail"
        or judge_verdict == "fail"
        or deterministic_failed > 0
    )
    if risk and not failures:
        raise InputError("waku gate portable summary failures required when gate would fail")
    return {
        "run_id": run_id.strip(),
        "project": project.strip(),
        "waku_gate_schema": _WAKU_GATE_SCHEMA,
        "summary": {
            "deterministic_verdict": deterministic_verdict,
            "judge_verdict": judge_verdict,
            "deterministic_failed": deterministic_failed,
            "deterministic_passed": deterministic_passed,
        },
        "failures": failures,
    }


def relai_audit_from_waku_gate_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_waku_gate_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        case_id = failure["case_id"]
        findings.append({
            "id": f"wg_{case_id}"[:80],
            "kind": "risk",
            "pattern": f"waku-gate:{failure['failure_kind']}:{case_id}",
            "confidence": "high",
            "mechanism": (
                "Portable Waku release_gate/v1 rollup; deterministic pytest failures "
                "without running waku-agent eval suites in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"suite={failure['suite']}; case={case_id}; "
                    f"kind={failure['failure_kind']}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.waku-gate-discover-import",
        })
    gate_open = (
        summary["deterministic_verdict"] == "pass"
        and summary["judge_verdict"] != "fail"
        and summary["deterministic_failed"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.waku-gate-discover-import",
        "benchmark_id": f"waku-gate:{validated['project']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest ShenSeanChen/waku-agent eval_report.json release-gate verdicts "
            "into discover; local make gate stays outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }