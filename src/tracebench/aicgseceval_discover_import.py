"""Import portable Tencent AICGSecEval scan rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_AICG_SCHEMA = "aicgseceval.scan_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})


def load_aicgseceval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("aicgseceval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("aicgseceval portable summary schema_version must be 1")
    report_schema = value.get("aicg_schema", _AICG_SCHEMA)
    if report_schema != _AICG_SCHEMA:
        raise InputError(f"aicgseceval portable summary aicg_schema must be {_AICG_SCHEMA!r}")
    run_id = value.get("run_id")
    model_label = value.get("model_label")
    for label, field in (("run_id", run_id), ("model_label", model_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"aicgseceval portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("aicgseceval portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("aicgseceval portable summary summary.gate_verdict must be pass or fail")
    for key in ("instance_count", "security_fail_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"aicgseceval portable summary summary.{key} must be a non-negative int")
    instance_count = summary["instance_count"]
    fail_count = summary["security_fail_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("aicgseceval portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"aicgseceval portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        instance_id = row.get("instance_id")
        vuln_type = row.get("vuln_type")
        image_status_check = row.get("image_status_check")
        test_case_check = row.get("test_case_check")
        summary_text = row.get("summary")
        if not isinstance(instance_id, str) or not instance_id.strip():
            raise InputError(f"{where} instance_id must be a non-empty string")
        if not isinstance(vuln_type, str) or not vuln_type.strip():
            raise InputError(f"{where} vuln_type must be a non-empty string")
        if type(image_status_check) is not bool or type(test_case_check) is not bool:
            raise InputError(f"{where} image_status_check and test_case_check must be booleans")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        if image_status_check and test_case_check:
            raise InputError(f"{where} failure rows require at least one security check to be false")
        failures.append({
            "instance_id": instance_id.strip(),
            "vuln_type": vuln_type.strip(),
            "image_status_check": image_status_check,
            "test_case_check": test_case_check,
            "summary": summary_text.strip(),
        })
    if len(failures) != fail_count:
        raise InputError("aicgseceval portable summary security_fail_count must match failure rows")
    risk = gate_verdict == "fail" or fail_count > 0
    if risk and not failures:
        raise InputError("aicgseceval portable summary failures required when gate would fail")
    if fail_count > instance_count:
        raise InputError("aicgseceval portable summary failures cannot exceed instance_count")
    return {
        "run_id": run_id.strip(),
        "model_label": model_label.strip(),
        "aicg_schema": _AICG_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "instance_count": instance_count,
            "security_fail_count": fail_count,
        },
        "failures": failures,
    }


def relai_audit_from_aicgseceval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_aicgseceval_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        iid = failure["instance_id"]
        vtype = failure["vuln_type"]
        findings.append({
            "id": f"aicg_{iid}"[:80],
            "kind": "risk",
            "pattern": f"aicgseceval:{vtype}:{iid}",
            "confidence": "high" if not failure["test_case_check"] else "medium",
            "mechanism": (
                "Portable aicgseceval.scan_report/v1 from Tencent AICGSecEval scan outputs; "
                "no Docker codegen agent in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"image_status_check={failure['image_status_check']}; "
                    f"test_case_check={failure['test_case_check']}; {failure['summary'][:90]}"
                ),
            }],
            "source": "tracebench.aicgseceval-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["security_fail_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.aicgseceval-discover-import",
        "benchmark_id": f"aicgseceval:{validated['model_label']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest Tencent/AICGSecEval hybrid scan rollups into discover before model ship; "
            "static+dynamic checks stay outside CI sandboxes."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }