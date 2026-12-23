"""Import portable ClawProBench scenario rollups into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_CLAWPRO_SCHEMA = "clawpro.benchmark_report/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_DIMENSIONS = frozenset({
    "tool_use",
    "planning",
    "constraints",
    "error_recovery",
    "synthesis",
    "safety",
})


def load_clawprobench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("clawprobench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("clawprobench portable summary schema_version must be 1")
    report_schema = value.get("clawpro_schema", _CLAWPRO_SCHEMA)
    if report_schema != _CLAWPRO_SCHEMA:
        raise InputError(
            f"clawprobench portable summary clawpro_schema must be {_CLAWPRO_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    model = value.get("model")
    profile = value.get("profile")
    for label, field in (("run_id", run_id), ("model", model), ("profile", profile)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"clawprobench portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("clawprobench portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("clawprobench portable summary summary.gate_verdict must be pass or fail")
    for key in ("scenario_count", "failed_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"clawprobench portable summary summary.{key} must be a non-negative int")
    scenario_count = summary["scenario_count"]
    failed_count = summary["failed_count"]
    weighted = summary.get("weighted_pass_rate")
    if weighted is not None:
        if not isinstance(weighted, (int, float)) or weighted < 0 or weighted > 1:
            raise InputError(
                "clawprobench portable summary summary.weighted_pass_rate must be in [0, 1] when provided"
            )
    raw_failures = value.get("failures", [])
    if not isinstance(raw_failures, list):
        raise InputError("clawprobench portable summary failures must be an array")
    failures: list[dict[str, Any]] = []
    for index, row in enumerate(raw_failures, start=1):
        where = f"clawprobench portable summary failures[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        scenario_id = row.get("scenario_id")
        dimension = row.get("dimension")
        score = row.get("score")
        pass_threshold = row.get("pass_threshold")
        summary_text = row.get("summary")
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise InputError(f"{where} scenario_id must be a non-empty string")
        if dimension not in _DIMENSIONS:
            raise InputError(f"{where} dimension must be one of {sorted(_DIMENSIONS)}")
        if not isinstance(score, (int, float)) or score < 0 or score > 1:
            raise InputError(f"{where} score must be a number in [0, 1]")
        if not isinstance(pass_threshold, (int, float)) or pass_threshold < 0 or pass_threshold > 1:
            raise InputError(f"{where} pass_threshold must be a number in [0, 1]")
        if score >= pass_threshold:
            raise InputError(f"{where} score must be below pass_threshold for failure rows")
        if not isinstance(summary_text, str) or not summary_text.strip():
            raise InputError(f"{where} summary must be a non-empty string")
        failures.append({
            "scenario_id": scenario_id.strip(),
            "dimension": dimension,
            "score": float(score),
            "pass_threshold": float(pass_threshold),
            "summary": summary_text.strip(),
        })
    risk = gate_verdict == "fail" or failed_count > 0
    if risk and not failures:
        raise InputError("clawprobench portable summary failures required when gate would fail")
    if len(failures) != failed_count:
        raise InputError("clawprobench portable summary failures length must match summary.failed_count")
    if failed_count > scenario_count:
        raise InputError("clawprobench portable summary failed_count cannot exceed scenario_count")
    return {
        "run_id": run_id.strip(),
        "model": model.strip(),
        "profile": profile.strip(),
        "clawpro_schema": _CLAWPRO_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "scenario_count": scenario_count,
            "failed_count": failed_count,
            **({"weighted_pass_rate": float(weighted)} if weighted is not None else {}),
        },
        "failures": failures,
    }


def relai_audit_from_clawprobench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_clawprobench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for failure in validated["failures"]:
        scenario_id = failure["scenario_id"]
        dimension = failure["dimension"]
        findings.append({
            "id": f"cp_{scenario_id}"[:80],
            "kind": "risk",
            "pattern": f"clawprobench:{dimension}:{scenario_id}",
            "confidence": "high" if failure["score"] < 0.3 else "medium",
            "mechanism": (
                "Portable clawpro.benchmark_report/v1 rollup from ClawProBench graded scenarios; "
                "no OpenClaw live runtime in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"dimension={dimension}; score={failure['score']:.2f}; "
                    f"threshold={failure['pass_threshold']:.2f}; {failure['summary'][:100]}"
                ),
            }],
            "source": "tracebench.clawprobench-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["failed_count"] == 0
        and not findings
    )
    gate_status = "pass" if gate_open else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.clawprobench-discover-import",
        "benchmark_id": (
            f"clawprobench:{validated['profile']}:{validated['model']}:{validated['run_id']}"
        ),
        "gate_status": gate_status,
        "relai_discover_hint": (
            "Digest suyoumo/ClawProBench deterministic scenario grades into discover; "
            "live OpenClaw runs stay outside CI."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }