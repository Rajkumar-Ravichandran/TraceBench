"""Import portable MLflow GenAI scorer rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_ML_SCHEMA = "mlflow.genai_scorer_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "scorer_missing",
    "inconclusive",
})


def load_mlflow_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("mlflow portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("mlflow portable summary schema_version must be 1")
    report_schema = value.get("ml_schema", _ML_SCHEMA)
    if report_schema != _ML_SCHEMA:
        raise InputError(f"mlflow portable summary ml_schema must be {_ML_SCHEMA!r}")
    run_id = value.get("run_id")
    experiment_name = value.get("experiment_name")
    eval_run_label = value.get("eval_run_label")
    for label, field in (
        ("run_id", run_id),
        ("experiment_name", experiment_name),
        ("eval_run_label", eval_run_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"mlflow portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("mlflow portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("mlflow portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("mlflow portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("scorer_count", "scorers_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"mlflow portable summary summary.{key} must be a non-negative int")
    scorer_count = summary["scorer_count"]
    scorers_passed = summary["scorers_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("scorer_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("mlflow portable summary scorer_results must be a non-empty array")
    if len(raw_rows) != scorer_count:
        raise InputError("mlflow portable summary scorer_results length must match summary.scorer_count")
    scorers: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"mlflow portable summary scorer_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        scorer_name = row.get("scorer_name")
        assessments_required = row.get("assessments_required")
        assessments_observed = row.get("assessments_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(scorer_name, str) or not scorer_name.strip():
            raise InputError(f"{where} scorer_name must be a non-empty string")
        scorer_name = scorer_name.strip()
        if scorer_name in seen:
            raise InputError(f"duplicate scorer_name {scorer_name!r}")
        seen.add(scorer_name)
        if type(assessments_required) is not int or assessments_required < 1:
            raise InputError(f"{where} assessments_required must be a positive int")
        if type(assessments_observed) is not int or assessments_observed < 0:
            raise InputError(f"{where} assessments_observed must be a non-negative int")
        if type(pass_count) is not int or pass_count < 0:
            raise InputError(f"{where} pass_count must be a non-negative int")
        if assessments_observed > assessments_required or pass_count > assessments_observed:
            raise InputError(f"{where} run counts must satisfy pass <= observed <= required")
        if type(pass_rate_milli) is not int or pass_rate_milli < 0 or pass_rate_milli > 1000:
            raise InputError(f"{where} pass_rate_milli must be 0-1000")
        expected_rate = (1000 * pass_count) // assessments_observed if assessments_observed else 0
        if pass_rate_milli != expected_rate:
            raise InputError(f"{where} pass_rate_milli must match pass_count/assessments_observed")
        if type(passed) is not bool:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = assessments_observed == assessments_required and pass_rate_milli >= min_pass_rate_milli
        if passed != should_pass:
            raise InputError(f"{where} passed must match GenAI scorer assessment coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed scorers must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "sample_shortfall" and assessments_observed >= assessments_required:
                raise InputError(f"{where} sample_shortfall requires observed < required")
            if gap_verdict == "pass_rate_floor" and pass_rate_milli >= min_pass_rate_milli:
                raise InputError(f"{where} pass_rate_floor requires rate below floor")
        entry: dict[str, Any] = {
            "scorer_name": scorer_name,
            "assessments_required": assessments_required,
            "assessments_observed": assessments_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        scorers.append(entry)
    if passed_seen != scorers_passed:
        raise InputError("mlflow portable summary scorers_passed must match passed scorer rows")
    expected_shortfall = scorer_count - scorers_passed
    if shortfall_count != expected_shortfall:
        raise InputError("mlflow portable summary coverage_shortfall_count must equal failed scorers")
    should_fail = scorers_passed != scorer_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("mlflow portable summary gate_verdict pass requires every scorer covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("mlflow portable summary gate_verdict fail requires scorer gaps")
    return {
        "run_id": run_id.strip(),
        "experiment_name": experiment_name.strip(),
        "eval_run_label": eval_run_label.strip(),
        "ml_schema": _ML_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "scorer_count": scorer_count,
            "scorers_passed": scorers_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "scorer_results": scorers,
    }


def relai_audit_from_mlflow_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_mlflow_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["scorer_results"]:
        if row["passed"]:
            continue
        name = row["scorer_name"]
        findings.append({
            "id": f"ml_{name}"[:80],
            "kind": "risk",
            "pattern": f"mlflow:{row['gap_verdict']}:{name}",
            "confidence": "high",
            "mechanism": (
                "Portable mlflow.genai_scorer_rollup/v1 from MLflow GenAI evaluate() scorer distill; "
                "no MLflow tracking server or live runs in TraceBench CI."
            ),
            "excerpts": [{
                "role": "genai_scorer_gap",
                "redacted_text": (
                    f"experiment={validated['experiment_name']}; rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['assessments_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.mlflow-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"mlflow portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.mlflow-discover-import",
        "benchmark_id": (
            f"mlflow:{validated['experiment_name']}:{validated['eval_run_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest MLflow GenAI scorer assessment gaps before ship; "
            "each judge scorer needs full eval row window and pass-rate floor — not one lucky batch."
        ),
        "findings": findings,
    }
