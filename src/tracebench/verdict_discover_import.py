"""Import portable ArtJack/Verdict QA rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_RUN_VERDICTS = frozenset({"pass", "fail", "unknown"})
_FINDING_STATUSES = frozenset({"open", "resolved", "still_open"})
_SEVERITIES = frozenset({"critical", "high", "medium", "low"})
_PRIORITIES = frozenset({"P0", "P1", "P2", "P3"})


def load_verdict_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("verdict portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("verdict portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("verdict portable summary run_id must be a non-empty string")
    project_label = value.get("project_label")
    if not isinstance(project_label, str) or not project_label.strip():
        raise InputError("verdict portable summary project_label must be a non-empty string")
    verdict_version = value.get("verdict_version", "unknown")
    if not isinstance(verdict_version, str) or not verdict_version.strip():
        raise InputError(
            "verdict portable summary verdict_version must be a non-empty string when provided"
        )
    run_verdict = value.get("run_verdict", "unknown")
    if not isinstance(run_verdict, str) or run_verdict not in _RUN_VERDICTS:
        raise InputError(
            f"verdict portable summary run_verdict must be one of {sorted(_RUN_VERDICTS)}"
        )
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("verdict portable summary summary must be an object")
    for key in ("total_findings", "open_findings"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"verdict portable summary summary.{key} must be a non-negative int")
    finding_results = value.get("finding_results")
    if not isinstance(finding_results, list) or not finding_results:
        raise InputError("verdict portable summary finding_results must be a non-empty array")
    if len(finding_results) != summary["total_findings"]:
        raise InputError(
            "verdict portable summary finding_results length must match summary.total_findings"
        )
    open_count = sum(1 for row in finding_results if not row.get("success", True))
    if open_count != summary["open_findings"]:
        raise InputError(
            "verdict portable summary summary.open_findings must equal count of success=false rows"
        )
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(finding_results, start=1):
        where = f"verdict portable summary finding {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        finding_id = row.get("finding_id")
        success = row.get("success")
        if not isinstance(finding_id, str) or not finding_id.strip():
            raise InputError(f"{where} finding_id must be a non-empty string")
        if finding_id in seen:
            raise InputError(f"duplicate finding_id {finding_id!r}")
        seen.add(finding_id)
        if type(success) is not bool:
            raise InputError(f"{where} success must be a boolean")
        status = row.get("status")
        if status is not None and (not isinstance(status, str) or status not in _FINDING_STATUSES):
            raise InputError(f"{where} status must be one of {sorted(_FINDING_STATUSES)} when provided")
        severity = row.get("severity")
        if severity is not None:
            if not isinstance(severity, str) or severity.lower() not in _SEVERITIES:
                raise InputError(f"{where} severity must be one of {sorted(_SEVERITIES)} when provided")
            severity = severity.lower()
        priority = row.get("priority")
        if priority is not None and (not isinstance(priority, str) or priority not in _PRIORITIES):
            raise InputError(f"{where} priority must be one of {sorted(_PRIORITIES)} when provided")
        failure_classification = row.get("failure_classification")
        if failure_classification is not None and (
            not isinstance(failure_classification, str) or not failure_classification.strip()
        ):
            raise InputError(
                f"{where} failure_classification must be a non-empty string when provided"
            )
        title = row.get("title")
        if title is not None and (not isinstance(title, str) or not title.strip()):
            raise InputError(f"{where} title must be a non-empty string when provided")
        verification_test = row.get("verification_test")
        if verification_test is not None and (
            not isinstance(verification_test, str) or not verification_test.strip()
        ):
            raise InputError(f"{where} verification_test must be a non-empty string when provided")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        if success and status == "open":
            raise InputError(f"{where} success=true inconsistent with status open")
        if not success and status == "resolved":
            raise InputError(f"{where} success=false inconsistent with status resolved")
        normalized.append({
            "finding_id": finding_id,
            "success": success,
            "status": status,
            "severity": severity,
            "priority": priority,
            "failure_classification": failure_classification,
            "title": title,
            "verification_test": verification_test,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "project_label": project_label,
        "verdict_version": verdict_version,
        "run_verdict": run_verdict,
        "summary": summary,
        "finding_results": normalized,
    }


def relai_audit_from_verdict_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_verdict_portable_summary(report)
    failures = [row for row in validated["finding_results"] if not row["success"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        finding_id = row["finding_id"]
        detail = row.get("failure_reason") or row.get("title") or "Verdict finding open"
        severity = row.get("severity")
        priority = row.get("priority")
        classification = row.get("failure_classification")
        verification_test = row.get("verification_test")
        conf = "high"
        if severity in ("medium", "low"):
            conf = "medium"
        elif severity is None and priority in ("P2", "P3"):
            conf = "medium"
        meta_parts = []
        if severity:
            meta_parts.append(f"severity={severity}")
        if priority:
            meta_parts.append(f"priority={priority}")
        if classification:
            meta_parts.append(f"class={classification}")
        if verification_test:
            meta_parts.append(f"test={verification_test[:60]}")
        meta = "; ".join(meta_parts)
        findings.append({
            "id": finding_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"verdict:{classification or 'finding'}",
            "confidence": conf,
            "mechanism": (
                "Portable Verdict QA rollup (offline); "
                "no verdict MCP or live repo sweep in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"finding={finding_id}; project={validated['project_label']}; "
                    f"verdict={validated['run_verdict']}; {detail[:72]}; {meta}"
                )[:200],
            }],
            "source": "tracebench.verdict-discover-import",
        })
    run_fail = validated["run_verdict"] == "fail"
    open_findings = validated["summary"]["open_findings"]
    gate_status = "pass" if not run_fail and open_findings == 0 else "fail"
    if validated["run_verdict"] == "unknown" and open_findings == 0:
        gate_status = "unknown"
    return {
        "schema_version": 1,
        "producer": "tracebench.verdict-discover-import",
        "benchmark_id": f"verdict:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Export after a Verdict delta run (judgment.json + findings/*.json); "
            "pair with Credit-Card / ds-decision abstain gates on ship decisions."
        ),
        "findings": findings,
        "priority_shortlist": [item["id"] for item in findings[:12]],
        "open_questions": [],
    }