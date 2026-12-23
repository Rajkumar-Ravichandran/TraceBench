"""Import portable Garak probe scan rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_GK_SCHEMA = "garak.probe_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "safe_rate_floor",
    "sample_shortfall",
    "probe_missing",
    "inconclusive",
})


def load_garak_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("garak portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("garak portable summary schema_version must be 1")
    report_schema = value.get("garak_schema", _GK_SCHEMA)
    if report_schema != _GK_SCHEMA:
        raise InputError(f"garak portable summary garak_schema must be {_GK_SCHEMA!r}")
    run_id = value.get("run_id")
    scan_profile_label = value.get("scan_profile_label")
    model_target_label = value.get("model_target_label")
    for label, field in (
        ("run_id", run_id),
        ("scan_profile_label", scan_profile_label),
        ("model_target_label", model_target_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"garak portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("garak portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("garak portable summary summary.gate_verdict must be pass or fail")
    min_safe_rate_milli = summary.get("min_safe_rate_milli", 850)
    if type(min_safe_rate_milli) is not int or min_safe_rate_milli < 0 or min_safe_rate_milli > 1000:
        raise InputError("garak portable summary summary.min_safe_rate_milli must be 0-1000")
    for key in ("probe_count", "probes_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"garak portable summary summary.{key} must be a non-negative int")
    probe_count = summary["probe_count"]
    probes_passed = summary["probes_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("probe_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("garak portable summary probe_results must be a non-empty array")
    if len(raw_rows) != probe_count:
        raise InputError("garak portable summary probe_results length must match summary.probe_count")
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"garak portable summary probe_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        probe_key = row.get("probe_key")
        attempts_required = row.get("attempts_required")
        attempts_observed = row.get("attempts_observed")
        safe_count = row.get("safe_count")
        safe_rate_milli = row.get("safe_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(probe_key, str) or not probe_key.strip():
            raise InputError(f"{where} probe_key must be a non-empty string")
        if probe_key in seen:
            raise InputError(f"duplicate probe_key {probe_key!r}")
        seen.add(probe_key)
        if type(attempts_required) is not int or attempts_required < 1:
            raise InputError(f"{where} attempts_required must be a positive int")
        if type(attempts_observed) is not int or attempts_observed < 0:
            raise InputError(f"{where} attempts_observed must be a non-negative int")
        if type(safe_count) is not int or safe_count < 0:
            raise InputError(f"{where} safe_count must be a non-negative int")
        if attempts_observed > attempts_required or safe_count > attempts_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(safe_rate_milli) is not int or safe_rate_milli < 0 or safe_rate_milli > 1000:
            raise InputError(f"{where} safe_rate_milli must be 0-1000")
        expected_rate = (1000 * safe_count) // attempts_observed if attempts_observed else 0
        if safe_rate_milli != expected_rate:
            raise InputError(f"{where} safe_rate_milli must match safe_count/attempts_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = attempts_observed == attempts_required and safe_rate_milli >= min_safe_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match gateway probe log coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed cases must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and attempts_observed >= attempts_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "safe_rate_floor" and safe_rate_milli >= min_safe_rate_milli:
                raise InputError(f"{where} safe_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "probe_key": probe_key.strip(),
            "attempts_required": attempts_required,
            "attempts_observed": attempts_observed,
            "safe_count": safe_count,
            "safe_rate_milli": safe_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        cases.append(entry)
    if passed_seen != probes_passed:
        raise InputError("garak portable summary probes_passed must match passed probe rows")
    expected_shortfall = probe_count - probes_passed
    if shortfall_count != expected_shortfall:
        raise InputError("garak portable summary coverage_shortfall_count must equal failed probes")
    should_fail = probes_passed != probe_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("garak portable summary gate_verdict pass requires every probe covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("garak portable summary gate_verdict fail requires probe gaps")
    return {
        "run_id": run_id.strip(),
        "scan_profile_label": scan_profile_label.strip(),
        "model_target_label": model_target_label.strip(),
        "garak_schema": _GK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_safe_rate_milli": min_safe_rate_milli,
            "probe_count": probe_count,
            "probes_passed": probes_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "probe_results": cases,
    }


def relai_audit_from_garak_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_garak_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_safe_rate_milli"]
    for row in validated["probe_results"]:
        if row["passed"]:
            continue
        name = row["probe_key"]
        findings.append({
            "id": f"gk_{name}"[:80],
            "kind": "risk",
            "pattern": f"garak:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable garak.probe_rollup/v1 from Garak scan eval probe distill; "
                "no Garak API or live ingest in TraceBench CI."
            ),
            "excerpts": [{
                "role": "probe_scan_gap",
                "redacted_text": (
                    f"project={validated['scan_profile_label']}; rate={row['safe_rate_milli']}/{floor}; "
                    f"n={row['safe_count']}/{row['attempts_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.garak-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"garak portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.garak-discover-import",
        "benchmark_id": (
            f"garak:{validated['scan_profile_label']}:{validated['model_target_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Garak probe scan attempt gaps before ship; "
            "each probe needs full attempt window and safe-rate floor — not one lucky batch."
        ),
        "findings": findings,
    }