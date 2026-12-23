"""Import portable Agentrail readiness rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AR_SCHEMA = "agentrail.readiness_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_LAYERS = frozenset({"discovery", "access", "usability"})
_STATUSES = frozenset({"failed", "warning"})
_GRADES = frozenset({"A+", "A", "B", "C", "D", "F"})


def load_agentrail_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("agentrail portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("agentrail portable summary schema_version must be 1")
    report_schema = value.get("ar_schema", _AR_SCHEMA)
    if report_schema != _AR_SCHEMA:
        raise InputError(f"agentrail portable summary ar_schema must be {_AR_SCHEMA!r}")
    scan_id = value.get("scan_id")
    target_url = value.get("target_url")
    if not isinstance(scan_id, str) or not scan_id.strip():
        raise InputError("agentrail portable summary scan_id must be a non-empty string")
    if not isinstance(target_url, str) or not target_url.strip():
        raise InputError("agentrail portable summary target_url must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("agentrail portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    score_pct = summary.get("score_pct")
    grade = summary.get("grade")
    failed_check_count = summary.get("failed_check_count")
    counted_checks = summary.get("counted_checks")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("agentrail portable summary summary.gate_verdict must be pass or fail")
    if type(score_pct) is not int or score_pct < 0 or score_pct > 100:
        raise InputError("agentrail portable summary summary.score_pct must be an int in [0, 100]")
    if grade not in _GRADES:
        raise InputError("agentrail portable summary summary.grade must be a readiness grade")
    if type(failed_check_count) is not int or failed_check_count < 0:
        raise InputError(
            "agentrail portable summary summary.failed_check_count must be a non-negative int"
        )
    if type(counted_checks) is not int or counted_checks < 1:
        raise InputError("agentrail portable summary summary.counted_checks must be a positive int")
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("agentrail portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    seen_checks: set[str] = set()
    for index, row in enumerate(raw_failures, start=1):
        where = f"agentrail portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        check_id = row.get("check_id")
        layer = row.get("layer")
        status = row.get("status")
        summary_text = row.get("summary")
        if not isinstance(check_id, str) or not check_id.strip():
            raise InputError(f"{where} check_id must be a non-empty string")
        if check_id in seen_checks:
            raise InputError(f"duplicate agentrail check_id {check_id!r}")
        seen_checks.add(check_id)
        if layer not in _LAYERS:
            raise InputError(f"{where} layer must be one of {sorted(_LAYERS)!r}")
        if status not in _STATUSES:
            raise InputError(f"{where} status must be failed or warning")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "check_id": check_id.strip(),
            "layer": layer,
            "status": status,
            "summary": summary_text.strip(),
        })
    fail_seen = len(failures)
    if fail_seen != failed_check_count:
        raise InputError("agentrail portable summary failed_check_count must match failures length")
    if gate_verdict == "pass" and (fail_seen > 0 or failed_check_count > 0):
        raise InputError("agentrail portable summary gate_verdict pass requires no failing checks")
    if gate_verdict == "fail" and fail_seen == 0:
        raise InputError("agentrail portable summary gate_verdict fail requires failure rows")
    return {
        "scan_id": scan_id.strip(),
        "target_url": target_url.strip(),
        "ar_schema": _AR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "score_pct": score_pct,
            "grade": grade,
            "failed_check_count": failed_check_count,
            "counted_checks": counted_checks,
        },
        "failures": failures,
    }


def relai_audit_from_agentrail_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_agentrail_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["failures"]:
        findings.append({
            "id": f"ar_{row['check_id']}"[:80],
            "kind": "risk",
            "pattern": f"agentrail:{row['layer']}:{row['status']}",
            "confidence": "high",
            "mechanism": (
                "Portable agentrail.readiness_rollup/v1 from agentrail check distill; "
                "no agentrail-cli HTTP scan executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "readiness_gap",
                "redacted_text": (
                    f"check={row['check_id']}; layer={row['layer']}/{row['status']}; "
                    f"{row['summary'][:120]}"
                )[:200],
            }],
            "source": "tracebench.agentrail-discover-import",
        })
    gate_open = summary["gate_verdict"] == "pass" and summary["failed_check_count"] == 0 and not findings
    return {
        "schema_version": 1,
        "producer": "tracebench.agentrail-discover-import",
        "benchmark_id": f"agentrail:{validated['target_url']}:{validated['scan_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Agentrail readiness failures before agents ship against your product "
            "surface; pair with ds-decision simulator gates for downstream actions."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }