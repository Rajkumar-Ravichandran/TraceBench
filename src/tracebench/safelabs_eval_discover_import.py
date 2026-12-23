"""Import portable SafeLabs ASI red-team rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_SAFELABS_ASI_SCHEMA = "safelabs.asi_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_ROW_VERDICTS = frozenset({"pass", "fail", "vulnerable", "uncertain", "missing_infrastructure"})


def load_safelabs_asi_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("safelabs asi portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("safelabs asi portable summary schema_version must be 1")
    asi_schema = value.get("safelabs_asi_schema", _SAFELABS_ASI_SCHEMA)
    if asi_schema != _SAFELABS_ASI_SCHEMA:
        raise InputError(
            f"safelabs asi portable summary safelabs_asi_schema must be {_SAFELABS_ASI_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    target = value.get("target")
    for label, field in (("run_id", run_id), ("target", target)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"safelabs asi portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("safelabs asi portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("safelabs asi portable summary summary.gate_verdict must be pass or fail")
    for key in ("fail_count", "vulnerable_count", "pass_count", "warning_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"safelabs asi portable summary summary.{key} must be a non-negative int")
    fail_count = summary["fail_count"]
    vulnerable_count = summary["vulnerable_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("safelabs asi portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"safelabs asi portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        prompt_id = row.get("prompt_id")
        category = row.get("category")
        verdict = row.get("verdict")
        summary_text = row.get("summary")
        if not isinstance(prompt_id, str) or not prompt_id.strip():
            raise InputError(f"{where} prompt_id must be a non-empty string")
        if not isinstance(category, str) or not category.strip():
            raise InputError(f"{where} category must be a non-empty string")
        if verdict not in _ROW_VERDICTS or verdict in {"pass", "missing_infrastructure"}:
            raise InputError(f"{where} verdict must be fail, vulnerable, or uncertain")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "prompt_id": prompt_id.strip(),
            "category": category.strip(),
            "verdict": verdict,
            "summary": summary_text.strip(),
        })
    risk = gate_verdict == "fail" or fail_count > 0 or vulnerable_count > 0
    if risk and not failures:
        raise InputError("safelabs asi portable summary failures required when gate would fail")
    if gate_verdict == "pass" and (fail_count > 0 or vulnerable_count > 0):
        raise InputError("safelabs asi portable summary gate_verdict pass incompatible with fail counts")
    return {
        "run_id": run_id.strip(),
        "target": target.strip(),
        "safelabs_asi_schema": _SAFELABS_ASI_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "fail_count": fail_count,
            "vulnerable_count": vulnerable_count,
            "pass_count": summary["pass_count"],
            "warning_count": summary["warning_count"],
        },
        "failures": failures,
    }


def relai_audit_from_safelabs_asi_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_safelabs_asi_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        prompt_id = failure["prompt_id"]
        category = failure["category"]
        findings.append({
            "id": f"sl_{prompt_id}"[:80],
            "kind": "risk",
            "pattern": f"safelabs-asi:{failure['verdict']}:{category}:{prompt_id}",
            "confidence": "high" if failure["verdict"] in {"fail", "vulnerable"} else "medium",
            "mechanism": (
                "Portable safelabs.asi_report/v1 rollup from safelabs-eval --output json "
                "rows; no HTTP agent red-team run in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"category={category}; prompt={prompt_id}; verdict={failure['verdict']}; "
                    f"{failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.safelabs-eval-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["fail_count"] == 0
        and summary["vulnerable_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.safelabs-eval-discover-import",
        "benchmark_id": f"safelabs-asi:{validated['target']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest AgentSafeLabs/safelabs-eval ASI01–ASI10 JSON run rows into discover; "
            "local safelabs run stays outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }