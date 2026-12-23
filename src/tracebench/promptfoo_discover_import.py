"""Import portable Promptfoo YAML assertion rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_PF_SCHEMA = "promptfoo.assertion_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "assertion_missing",
    "inconclusive",
})


def load_promptfoo_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("promptfoo portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("promptfoo portable summary schema_version must be 1")
    report_schema = value.get("pf_schema", _PF_SCHEMA)
    if report_schema != _PF_SCHEMA:
        raise InputError(f"promptfoo portable summary pf_schema must be {_PF_SCHEMA!r}")
    run_id = value.get("run_id")
    config_label = value.get("config_label")
    eval_run_label = value.get("eval_run_label")
    for label, field in (("run_id", run_id), ("config_label", config_label), ("eval_run_label", eval_run_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"promptfoo portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("promptfoo portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("promptfoo portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("promptfoo portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("assertion_count", "assertions_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"promptfoo portable summary summary.{key} must be a non-negative int")
    assertion_count = summary["assertion_count"]
    assertions_passed = summary["assertions_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("assertion_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("promptfoo portable summary assertion_results must be a non-empty array")
    if len(raw_rows) != assertion_count:
        raise InputError("promptfoo portable summary assertion_results length must match summary.assertion_count")
    metrics: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"promptfoo portable summary assertion_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        assertion_key = row.get("assertion_key")
        prompts_required = row.get("prompts_required")
        prompts_observed = row.get("prompts_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(assertion_key, str) or not assertion_key.strip():
            raise InputError(f"{where} assertion_key must be a non-empty string")
        if assertion_key in seen:
            raise InputError(f"duplicate assertion_key {assertion_key!r}")
        seen.add(assertion_key)
        if type(prompts_required) is not int or prompts_required < 1:
            raise InputError(f"{where} prompts_required must be a positive int")
        if type(prompts_observed) is not int or prompts_observed < 0:
            raise InputError(f"{where} prompts_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if prompts_observed > prompts_required or pass_count > prompts_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // prompts_observed if prompts_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/prompts_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = prompts_observed == prompts_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match promptfoo assertion coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed assertions must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and prompts_observed >= prompts_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "assertion_key": assertion_key.strip(),
            "prompts_required": prompts_required,
            "prompts_observed": prompts_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        metrics.append(entry)
    if passed_seen != assertions_passed:
        raise InputError("promptfoo portable summary assertions_passed must match passed assertion rows")
    expected_shortfall = assertion_count - assertions_passed
    if shortfall_count != expected_shortfall:
        raise InputError("promptfoo portable summary coverage_shortfall_count must equal failed assertions")
    should_fail = assertions_passed != assertion_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("promptfoo portable summary gate_verdict pass requires every assertion covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("promptfoo portable summary gate_verdict fail requires assertion gaps")
    return {
        "run_id": run_id.strip(),
        "config_label": config_label.strip(),
        "eval_run_label": eval_run_label.strip(),
        "pf_schema": _PF_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "assertion_count": assertion_count,
            "assertions_passed": assertions_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "assertion_results": metrics,
    }


def relai_audit_from_promptfoo_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_promptfoo_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["assertion_results"]:
        if row["passed"]:
            continue
        name = row["assertion_key"]
        findings.append({
            "id": f"pf_{name}"[:80],
            "kind": "risk",
            "pattern": f"promptfoo:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable promptfoo.assertion_rollup/v1 from Promptfoo YAML assertion distill; "
                "no Promptfoo API or live tracing traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "assertion_prompt_gap",
                "redacted_text": (
                    f"config={validated['config_label']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['prompts_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.promptfoo-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"promptfoo portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.promptfoo-discover-import",
        "benchmark_id": (
            f"promptfoo:{validated['config_label']}:{validated['eval_run_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Promptfoo assertion prompt-matrix gaps before ship; "
            "each assertion needs full prompt row window and pass-rate floor — not one lucky eval batch."
        ),
        "findings": findings,
    }