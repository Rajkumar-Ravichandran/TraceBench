"""Import portable Langfuse trace score rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LF_SCHEMA = "langfuse.score_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "score_missing",
    "inconclusive",
})


def load_langfuse_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("langfuse portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("langfuse portable summary schema_version must be 1")
    report_schema = value.get("lf_schema", _LF_SCHEMA)
    if report_schema != _LF_SCHEMA:
        raise InputError(f"langfuse portable summary lf_schema must be {_LF_SCHEMA!r}")
    run_id = value.get("run_id")
    project_label = value.get("project_label")
    trace_filter_label = value.get("trace_filter_label")
    for label, field in (("run_id", run_id), ("project_label", project_label), ("trace_filter_label", trace_filter_label)):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"langfuse portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("langfuse portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("langfuse portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("langfuse portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("score_count", "scores_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"langfuse portable summary summary.{key} must be a non-negative int")
    score_count = summary["score_count"]
    scores_passed = summary["scores_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_scores = value.get("score_results")
    if not isinstance(raw_scores, list) or not raw_scores:
        raise InputError("langfuse portable summary score_results must be a non-empty array")
    if len(raw_scores) != score_count:
        raise InputError("langfuse portable summary score_results length must match summary.score_count")
    scores: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_scores, start=1):
        where = f"langfuse portable summary score_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        score_name = row.get("score_name")
        samples_required = row.get("samples_required")
        samples_observed = row.get("samples_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(score_name, str) or not score_name.strip():
            raise InputError(f"{where} score_name must be a non-empty string")
        if score_name in seen:
            raise InputError(f"duplicate score_name {score_name!r}")
        seen.add(score_name)
        if type(samples_required) is not int or samples_required < 1:
            raise InputError(f"{where} samples_required must be a positive int")
        if type(samples_observed) is not int or samples_observed < 0:
            raise InputError(f"{where} samples_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if samples_observed > samples_required or pass_count > samples_observed:
            raise InputError(f"{where} sample counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // samples_observed if samples_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/samples_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            samples_observed == samples_required
            and pass_rate_milli >= min_pass_rate_milli
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match score coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed scores must not include gap fields")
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
            "score_name": score_name.strip(),
            "samples_required": samples_required,
            "samples_observed": samples_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        scores.append(entry)
    if passed_seen != scores_passed:
        raise InputError("langfuse portable summary scores_passed must match passed score rows")
    expected_shortfall = score_count - scores_passed
    if shortfall_count != expected_shortfall:
        raise InputError("langfuse portable summary coverage_shortfall_count must equal failed scores")
    should_fail = scores_passed != score_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("langfuse portable summary gate_verdict pass requires every named score covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("langfuse portable summary gate_verdict fail requires score gaps")
    return {
        "run_id": run_id.strip(),
        "project_label": project_label.strip(),
        "trace_filter_label": trace_filter_label.strip(),
        "lf_schema": _LF_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "score_count": score_count,
            "scores_passed": scores_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "score_results": scores,
    }


def relai_audit_from_langfuse_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_langfuse_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["score_results"]:
        if row["passed"]:
            continue
        score_name = row["score_name"]
        findings.append({
            "id": f"lf_{score_name}"[:80],
            "kind": "risk",
            "pattern": f"langfuse:{row['gap_verdict']}:{score_name}",
            "confidence": "high",
            "mechanism": (
                "Portable langfuse.score_rollup/v1 from Langfuse trace score distill; "
                "no Langfuse API or live observability traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "score_coverage_gap",
                "redacted_text": (
                    f"project={validated['project_label']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['samples_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.langfuse-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"langfuse portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.langfuse-discover-import",
        "benchmark_id": (
            f"langfuse:{validated['project_label']}:{validated['trace_filter_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Langfuse named-score coverage gaps before ship; "
            "each eval score needs full sample window and pass-rate floor — not a single green trace."
        ),
        "findings": findings,
    }