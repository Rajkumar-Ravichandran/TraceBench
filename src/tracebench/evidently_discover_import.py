"""Import portable Evidently LLM descriptor rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_EV_SCHEMA = "evidently.descriptor_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "descriptor_missing",
    "inconclusive",
})


def load_evidently_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("evidently portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("evidently portable summary schema_version must be 1")
    report_schema = value.get("ev_schema", _EV_SCHEMA)
    if report_schema != _EV_SCHEMA:
        raise InputError(f"evidently portable summary ev_schema must be {_EV_SCHEMA!r}")
    run_id = value.get("run_id")
    project_name = value.get("project_name")
    snapshot_label = value.get("snapshot_label")
    for label, field in (
        ("run_id", run_id),
        ("project_name", project_name),
        ("snapshot_label", snapshot_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"evidently portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("evidently portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("evidently portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("evidently portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("descriptor_count", "descriptors_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"evidently portable summary summary.{key} must be a non-negative int")
    descriptor_count = summary["descriptor_count"]
    descriptors_passed = summary["descriptors_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("descriptor_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("evidently portable summary descriptor_results must be a non-empty array")
    if len(raw_rows) != descriptor_count:
        raise InputError("evidently portable summary descriptor_results length must match summary.descriptor_count")
    descriptors: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"evidently portable summary descriptor_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        descriptor_key = row.get("descriptor_key")
        samples_required = row.get("samples_required")
        samples_observed = row.get("samples_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(descriptor_key, str) or not descriptor_key.strip():
            raise InputError(f"{where} descriptor_key must be a non-empty string")
        if descriptor_key in seen:
            raise InputError(f"duplicate descriptor_key {descriptor_key!r}")
        seen.add(descriptor_key)
        if type(samples_required) is not int or samples_required < 1:
            raise InputError(f"{where} samples_required must be a positive int")
        if type(samples_observed) is not int or samples_observed < 0:
            raise InputError(f"{where} samples_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if samples_observed > samples_required or pass_count > samples_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // samples_observed if samples_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/samples_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = samples_observed == samples_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match Evidently descriptor coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed descriptors must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and samples_observed >= samples_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "descriptor_key": descriptor_key.strip(),
            "samples_required": samples_required,
            "samples_observed": samples_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        descriptors.append(entry)
    if passed_seen != descriptors_passed:
        raise InputError("evidently portable summary descriptors_passed must match passed descriptor rows")
    expected_shortfall = descriptor_count - descriptors_passed
    if shortfall_count != expected_shortfall:
        raise InputError("evidently portable summary coverage_shortfall_count must equal failed descriptors")
    should_fail = descriptors_passed != descriptor_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("evidently portable summary gate_verdict pass requires every descriptor covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("evidently portable summary gate_verdict fail requires descriptor gaps")
    return {
        "run_id": run_id.strip(),
        "project_name": project_name.strip(),
        "snapshot_label": snapshot_label.strip(),
        "ev_schema": _EV_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "descriptor_count": descriptor_count,
            "descriptors_passed": descriptors_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "descriptor_results": descriptors,
    }


def relai_audit_from_evidently_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_evidently_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["descriptor_results"]:
        if row["passed"]:
            continue
        key = row["descriptor_key"]
        findings.append({
            "id": f"ev_{key}"[:80],
            "kind": "risk",
            "pattern": f"evidently:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable evidently.descriptor_rollup/v1 from Evidently LLM test snapshot distill; "
                "no Evidently API or live UI traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "llm_descriptor_gap",
                "redacted_text": (
                    f"project={validated['project_name']}; snapshot={validated['snapshot_label']}; "
                    f"rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['samples_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.evidently-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"evidently portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.evidently-discover-import",
        "benchmark_id": (
            f"evidently:{validated['project_name']}:{validated['snapshot_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Evidently LLM descriptor coverage gaps before ship; "
            "each snapshot descriptor needs full sample window and pass-rate floor — not one lucky batch."
        ),
        "findings": findings,
    }