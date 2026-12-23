"""Import portable Uber ADR detector analysis rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ADR_SCHEMA = "adr.detector_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_ERROR_KINDS = frozenset({"false_negative", "false_positive"})


def load_adr_detector_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("adr detector portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("adr detector portable summary schema_version must be 1")
    report_schema = value.get("adr_schema", _ADR_SCHEMA)
    if report_schema != _ADR_SCHEMA:
        raise InputError(f"adr detector portable summary adr_schema must be {_ADR_SCHEMA!r}")
    run_id = value.get("run_id")
    detector = value.get("detector")
    benchmark_type = value.get("benchmark_type", "adr_bench")
    for label, field in (("run_id", run_id), ("detector", detector)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"adr detector portable summary {label} must be a non-empty string")
    if not isinstance(benchmark_type, str) or not benchmark_type.strip():
        raise InputError("adr detector portable summary benchmark_type must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("adr detector portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("adr detector portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "false_negative_count", "false_positive_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"adr detector portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    fn_count = summary["false_negative_count"]
    fp_count = summary["false_positive_count"]
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("adr detector portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    counted_fn = 0
    counted_fp = 0
    for index, row in enumerate(raw_failures, start=1):
        where = f"adr detector portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        error_kind = row.get("error_kind")
        ground_truth_malicious = row.get("ground_truth_malicious")
        predicted_malicious = row.get("predicted_malicious")
        summary_text = row.get("summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if error_kind not in _ERROR_KINDS:
            raise InputError(f"{where} error_kind must be false_negative or false_positive")
        if type(ground_truth_malicious) is not bool or type(predicted_malicious) is not bool:
            raise InputError(f"{where} ground_truth_malicious and predicted_malicious must be booleans")
        if error_kind == "false_negative":
            if not ground_truth_malicious or predicted_malicious:
                raise InputError(f"{where} false_negative rows require malicious ground truth and benign prediction")
            counted_fn += 1
        else:
            if ground_truth_malicious or not predicted_malicious:
                raise InputError(f"{where} false_positive rows require benign ground truth and malicious prediction")
            counted_fp += 1
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "task_id": task_id.strip(),
            "error_kind": error_kind,
            "ground_truth_malicious": ground_truth_malicious,
            "predicted_malicious": predicted_malicious,
            "summary": summary_text.strip(),
        })
    if counted_fn != fn_count or counted_fp != fp_count:
        raise InputError("adr detector portable summary failure counts must match failure rows")
    if len(failures) != fn_count + fp_count:
        raise InputError("adr detector portable summary failures length must match FN+FP counts")
    risk = gate_verdict == "fail" or fn_count > 0
    if risk and not failures:
        raise InputError("adr detector portable summary failures required when gate would fail")
    if fn_count + fp_count > task_count:
        raise InputError("adr detector portable summary errors cannot exceed task_count")
    return {
        "run_id": run_id.strip(),
        "detector": detector.strip(),
        "benchmark_type": benchmark_type.strip(),
        "adr_schema": _ADR_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "false_negative_count": fn_count,
            "false_positive_count": fp_count,
        },
        "failures": failures,
    }


def relai_audit_from_adr_detector_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_adr_detector_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        task_id = failure["task_id"]
        kind = failure["error_kind"]
        severity = "high" if kind == "false_negative" else "medium"
        findings.append({
            "id": f"adr_{task_id}_{kind}"[:80],
            "kind": "risk",
            "pattern": f"adr-detector:{kind}:{task_id}",
            "confidence": severity,
            "mechanism": (
                "Portable adr.detector_report/v1 rollup from Uber ADR-Bench detector analysis; "
                "no MCP / LLM detector runs in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"{kind}; gt_malicious={failure['ground_truth_malicious']}; "
                    f"pred_malicious={failure['predicted_malicious']}; {failure['summary'][:90]}"
                ),
            }],
            "source": "tracebench.adr-detector-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["false_negative_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.adr-detector-discover-import",
        "benchmark_id": (
            f"adr-detector:{validated['benchmark_type']}:{validated['detector']}:{validated['run_id']}"
        ),
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest uber/ADR detector confusion-matrix misses into discover before rollout; "
            "live ADR-Bench runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }