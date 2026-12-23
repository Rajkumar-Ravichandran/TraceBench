"""Import portable Portkey guardrail policy rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PK_SCHEMA = "portkey.guardrail_policy_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "clean_rate_floor",
    "sample_shortfall",
    "policy_missing",
    "inconclusive",
})


def load_portkey_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("portkey portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("portkey portable summary schema_version must be 1")
    report_schema = value.get("pk_schema", _PK_SCHEMA)
    if report_schema != _PK_SCHEMA:
        raise InputError(f"portkey portable summary pk_schema must be {_PK_SCHEMA!r}")
    run_id = value.get("run_id")
    gateway_profile_label = value.get("gateway_profile_label")
    virtual_key_label = value.get("virtual_key_label")
    for label, field in (
        ("run_id", run_id),
        ("gateway_profile_label", gateway_profile_label),
        ("virtual_key_label", virtual_key_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"portkey portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("portkey portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("portkey portable summary summary.gate_verdict must be pass or fail")
    min_clean_rate_milli = summary.get("min_clean_rate_milli", 850)
    if type(min_clean_rate_milli) is not int or min_clean_rate_milli < 0 or min_clean_rate_milli > 1000:
        raise InputError("portkey portable summary summary.min_clean_rate_milli must be 0-1000")
    for key in ("policy_count", "policies_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"portkey portable summary summary.{key} must be a non-negative int")
    policy_count = summary["policy_count"]
    policies_passed = summary["policies_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("policy_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("portkey portable summary policy_results must be a non-empty array")
    if len(raw_rows) != policy_count:
        raise InputError("portkey portable summary policy_results length must match summary.policy_count")
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"portkey portable summary policy_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        policy_key = row.get("policy_key")
        checks_required = row.get("checks_required")
        checks_observed = row.get("checks_observed")
        clean_count = row.get("clean_count")
        clean_rate_milli = row.get("clean_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(policy_key, str) or not policy_key.strip():
            raise InputError(f"{where} policy_key must be a non-empty string")
        if policy_key in seen:
            raise InputError(f"duplicate policy_key {policy_key!r}")
        seen.add(policy_key)
        if type(checks_required) is not int or checks_required < 1:
            raise InputError(f"{where} checks_required must be a positive int")
        if type(checks_observed) is not int or checks_observed < 0:
            raise InputError(f"{where} checks_observed must be a non-negative int")
        if type(clean_count) is not int or clean_count < 0:
            raise InputError(f"{where} clean_count must be a non-negative int")
        if checks_observed > checks_required or clean_count > checks_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(clean_rate_milli) is not int or clean_rate_milli < 0 or clean_rate_milli > 1000:
            raise InputError(f"{where} clean_rate_milli must be 0-1000")
        expected_rate = (1000 * clean_count) // checks_observed if checks_observed else 0
        if clean_rate_milli != expected_rate:
            raise InputError(f"{where} clean_rate_milli must match clean_count/checks_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = checks_observed == checks_required and clean_rate_milli >= min_clean_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match gateway policy log coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed cases must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and checks_observed >= checks_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "clean_rate_floor" and clean_rate_milli >= min_clean_rate_milli:
                raise InputError(f"{where} clean_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "policy_key": policy_key.strip(),
            "checks_required": checks_required,
            "checks_observed": checks_observed,
            "clean_count": clean_count,
            "clean_rate_milli": clean_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        cases.append(entry)
    if passed_seen != policies_passed:
        raise InputError("portkey portable summary policies_passed must match passed policy rows")
    expected_shortfall = policy_count - policies_passed
    if shortfall_count != expected_shortfall:
        raise InputError("portkey portable summary coverage_shortfall_count must equal failed policys")
    should_fail = policies_passed != policy_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("portkey portable summary gate_verdict pass requires every policy covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("portkey portable summary gate_verdict fail requires policy gaps")
    return {
        "run_id": run_id.strip(),
        "gateway_profile_label": gateway_profile_label.strip(),
        "virtual_key_label": virtual_key_label.strip(),
        "pk_schema": _PK_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_clean_rate_milli": min_clean_rate_milli,
            "policy_count": policy_count,
            "policies_passed": policies_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "policy_results": cases,
    }


def relai_audit_from_portkey_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_portkey_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_clean_rate_milli"]
    for row in validated["policy_results"]:
        if row["passed"]:
            continue
        name = row["policy_key"]
        findings.append({
            "id": f"pk_{name}"[:80],
            "kind": "risk",
            "pattern": f"portkey:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable portkey.guardrail_policy_rollup/v1 from Portkey gateway eval policy distill; "
                "no Portkey API or live ingest in TraceBench CI."
            ),
            "excerpts": [{
                "role": "policy_scan_gap",
                "redacted_text": (
                    f"project={validated['gateway_profile_label']}; rate={row['clean_rate_milli']}/{floor}; "
                    f"n={row['clean_count']}/{row['checks_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.portkey-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"portkey portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.portkey-discover-import",
        "benchmark_id": (
            f"portkey:{validated['gateway_profile_label']}:{validated['virtual_key_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Portkey guardrail policy check gaps before ship; "
            "each policy needs full check window and safe-rate floor — not one lucky batch."
        ),
        "findings": findings,
    }