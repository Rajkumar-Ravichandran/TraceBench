"""Import portable Shannon scan receipt rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SHANNON_SCHEMA = "shannon.scan_receipt/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_FAIL_GATES = frozenset({"none", "low", "medium", "high", "critical"})
_SEVERITIES = frozenset({"low", "medium", "high", "critical"})
_SEV_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
_FORBIDDEN_KEYS = frozenset({
    "api_key", "apikey", "authorization", "cookie", "password", "secret", "token",
    "command", "payload", "poc", "curl", "exploit_steps", "request",
})


def _reject_secrets(obj: Any, loc: str) -> None:
    if isinstance(obj, dict):
        for key in obj:
            if key in _FORBIDDEN_KEYS:
                raise InputError(f"{loc} must not record attack or credential fields")
        for key, value in obj.items():
            if key not in _FORBIDDEN_KEYS:
                _reject_secrets(value, f"{loc}.{key}")
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            _reject_secrets(value, f"{loc}[{index}]")


def load_shannon_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("shannon portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("shannon portable summary schema_version must be 1")
    report_schema = value.get("shannon_schema", _SHANNON_SCHEMA)
    if report_schema != _SHANNON_SCHEMA:
        raise InputError(f"shannon portable summary shannon_schema must be {_SHANNON_SCHEMA!r}")
    run_id = value.get("run_id")
    target_label = value.get("target_label")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("shannon portable summary run_id must be a non-empty string")
    if not isinstance(target_label, str) or not target_label.strip():
        raise InputError("shannon portable summary target_label must be a non-empty string")
    if "://" in target_label:
        raise InputError("shannon portable summary target_label must be a redacted label, not a URL")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("shannon portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("shannon portable summary summary.gate_verdict must be pass or fail")
    fail_on_severity = summary.get("fail_on_severity")
    if fail_on_severity not in _FAIL_GATES:
        raise InputError("shannon portable summary summary.fail_on_severity must be a severity gate")
    ci_failed = summary.get("ci_failed")
    if type(ci_failed) is not bool:
        raise InputError("shannon portable summary summary.ci_failed must be a boolean")
    for key in ("exploited_count", "hypothesis_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"shannon portable summary summary.{key} must be a non-negative int")
    exploited_count = summary["exploited_count"]
    hypothesis_count = summary["hypothesis_count"]
    raw_findings = value.get("findings")
    if not isinstance(raw_findings, list):
        raise InputError("shannon portable summary findings must be an array")
    findings_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, row in enumerate(raw_findings, start=1):
        where = f"shannon portable summary findings[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        finding_id = row.get("id")
        status = row.get("status")
        severity = row.get("severity")
        if not isinstance(finding_id, str) or not finding_id.strip() or finding_id in seen_ids:
            raise InputError(f"{where} id must be a unique non-empty string")
        seen_ids.add(finding_id)
        if status == "hypothesis":
            raise InputError("a hypothesis is not a report and must not appear in findings")
        if status != "exploited":
            raise InputError(f"{where} status must be exploited")
        if severity not in _SEVERITIES:
            raise InputError(f"{where} severity must be low, medium, high, or critical")
        findings_rows.append({
            "id": finding_id.strip(),
            "status": status,
            "severity": severity,
        })
    _reject_secrets(value, "shannon portable summary")
    if len(findings_rows) != exploited_count:
        raise InputError("shannon portable summary exploited_count must match exploited findings length")
    floor = _SEV_RANK.get(fail_on_severity, 0) if fail_on_severity != "none" else 0
    should_fail = any(_SEV_RANK[item["severity"]] >= floor for item in findings_rows) if floor else False
    if ci_failed and not should_fail:
        raise InputError(
            "shannon portable summary ci_failed requires an exploited finding at or above fail_on_severity"
        )
    if not ci_failed and should_fail:
        raise InputError("shannon portable summary ci_failed must be true when gate severity is met")
    if gate_verdict == "pass" and (ci_failed or findings_rows):
        raise InputError("shannon portable summary gate_verdict pass requires no failing receipt")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("shannon portable summary gate_verdict fail requires a gated exploited finding")
    return {
        "run_id": run_id.strip(),
        "target_label": target_label.strip(),
        "shannon_schema": _SHANNON_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "fail_on_severity": fail_on_severity,
            "ci_failed": ci_failed,
            "exploited_count": exploited_count,
            "hypothesis_count": hypothesis_count,
        },
        "findings": findings_rows,
    }


def relai_audit_from_shannon_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_shannon_portable_summary(report)
    summary = validated["summary"]
    fail_gate = summary["fail_on_severity"]
    floor = _SEV_RANK.get(fail_gate, 0) if fail_gate != "none" else 0
    findings: list[dict[str, Any]] = []
    for row in validated["findings"]:
        if floor and _SEV_RANK[row["severity"]] < floor:
            continue
        finding_id = row["id"]
        findings.append({
            "id": f"sh_{finding_id}"[:80],
            "kind": "risk",
            "pattern": f"shannon:exploited:{finding_id}:{row['severity']}",
            "confidence": "high" if row["severity"] in {"high", "critical"} else "medium",
            "mechanism": (
                "Portable shannon.scan_receipt/v1 from authorized Shannon OSS scan distill; "
                "no live pentest, targets, or payloads executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "exploit_evidence",
                "redacted_text": (
                    f"target={validated['target_label']}; severity={row['severity']}; "
                    f"gate>={fail_gate}; hypotheses_discarded={summary['hypothesis_count']}"
                )[:200],
            }],
            "source": "tracebench.shannon-discover-import",
        })
    gate_open = summary["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"shannon portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.shannon-discover-import",
        "benchmark_id": f"shannon:{validated['target_label']}:{validated['run_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Shannon exploited-finding receipts before agentic security ship; "
            "hypotheses do not fail the pipeline — only gated exploited severities do."
        ),
        "findings": findings,
    }