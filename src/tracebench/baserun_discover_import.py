"""Import portable Baserun per-experiment rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_BASERUN_SCHEMA = "baserun.experiment_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "case_coverage_shortfall",
    "latency_p95_spike",
    "cost_cap_exceeded",
    "inconclusive",
})


def load_baserun_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("baserun portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("baserun portable summary schema_version must be 1")
    report_schema = value.get("baserun_schema", _BASERUN_SCHEMA)
    if report_schema != _BASERUN_SCHEMA:
        raise InputError(f"baserun portable summary baserun_schema must be {_BASERUN_SCHEMA!r}")
    run_id = value.get("run_id")
    project_slug = value.get("project_slug")
    workspace_id = value.get("workspace_id")
    eval_suite_label = value.get("eval_suite_label")
    for label, field in (
        ("run_id", run_id),
        ("project_slug", project_slug),
        ("workspace_id", workspace_id),
        ("eval_suite_label", eval_suite_label),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"baserun portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("baserun portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("baserun portable summary summary.gate_verdict must be pass or fail")
    for key in ("experiment_count", "experiments_passed", "experiment_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"baserun portable summary summary.{key} must be a non-negative int")
    experiment_count = summary["experiment_count"]
    experiments_passed = summary["experiments_passed"]
    shortfall_count = summary["experiment_shortfall_count"]
    raw_rows = value.get("experiment_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("baserun portable summary experiment_results must be a non-empty array")
    if len(raw_rows) != experiment_count:
        raise InputError(
            "baserun portable summary experiment_results length must match summary.experiment_count"
        )
    experiments: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"baserun portable summary experiment_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        experiment_key = row.get("experiment_key")
        cases_budget = row.get("cases_budget")
        cases_run = row.get("cases_run")
        latency_p95_ms = row.get("latency_p95_ms")
        latency_ceiling_ms = row.get("latency_ceiling_ms")
        cost_milli = row.get("cost_milli")
        cost_cap_milli = row.get("cost_cap_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(experiment_key, str) or not experiment_key.strip():
            raise InputError(f"{where} experiment_key must be a non-empty string")
        if experiment_key in seen:
            raise InputError(f"duplicate experiment_key {experiment_key!r}")
        seen.add(experiment_key)
        if type(cases_budget) is not int or cases_budget < 1:
            raise InputError(f"{where} cases_budget must be a positive int")
        if type(cases_run) is not int or cases_run < 0:
            raise InputError(f"{where} cases_run must be a non-negative int")
        if cases_run > cases_budget:
            raise InputError(f"{where} cases_run cannot exceed cases_budget")
        if type(latency_p95_ms) is not int or latency_p95_ms < 0:
            raise InputError(f"{where} latency_p95_ms must be a non-negative int")
        if type(latency_ceiling_ms) is not int or latency_ceiling_ms < 1:
            raise InputError(f"{where} latency_ceiling_ms must be a positive int")
        if type(cost_milli) is not int or cost_milli < 0:
            raise InputError(f"{where} cost_milli must be a non-negative int")
        if type(cost_cap_milli) is not int or cost_cap_milli < 1:
            raise InputError(f"{where} cost_cap_milli must be a positive int")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            cases_run == cases_budget
            and latency_p95_ms <= latency_ceiling_ms
            and cost_milli <= cost_cap_milli
        )
        if passed != should_pass:
            raise InputError(
                f"{where} passed must match Baserun per-experiment eval budget contract"
            )
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed experiment rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "case_coverage_shortfall" and cases_run >= cases_budget:
                raise InputError(
                    f"{where} case_coverage_shortfall requires cases_run below cases_budget"
                )
            if gap_verdict == "latency_p95_spike" and not (
                cases_run == cases_budget and latency_p95_ms > latency_ceiling_ms
            ):
                raise InputError(
                    f"{where} latency_p95_spike requires full case coverage with "
                    "latency_p95_ms above latency_ceiling_ms"
                )
            if gap_verdict == "cost_cap_exceeded" and not (
                cases_run == cases_budget
                and latency_p95_ms <= latency_ceiling_ms
                and cost_milli > cost_cap_milli
            ):
                raise InputError(
                    f"{where} cost_cap_exceeded requires coverage and latency met with "
                    "cost_milli above cost_cap_milli"
                )
        entry: dict[str, Any] = {
            "experiment_key": experiment_key.strip(),
            "cases_budget": cases_budget,
            "cases_run": cases_run,
            "latency_p95_ms": latency_p95_ms,
            "latency_ceiling_ms": latency_ceiling_ms,
            "cost_milli": cost_milli,
            "cost_cap_milli": cost_cap_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        experiments.append(entry)
    if passed_seen != experiments_passed:
        raise InputError(
            "baserun portable summary experiments_passed must match passed experiment rows"
        )
    expected_shortfall = experiment_count - experiments_passed
    if shortfall_count != expected_shortfall:
        raise InputError(
            "baserun portable summary experiment_shortfall_count must equal failed experiments"
        )
    should_fail = experiments_passed != experiment_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError(
            "baserun portable summary gate_verdict pass requires every experiment within budgets"
        )
    if gate_verdict == "fail" and not should_fail:
        raise InputError("baserun portable summary gate_verdict fail requires experiment gaps")
    return {
        "run_id": run_id.strip(),
        "project_slug": project_slug.strip(),
        "workspace_id": workspace_id.strip(),
        "eval_suite_label": eval_suite_label.strip(),
        "baserun_schema": _BASERUN_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "experiment_count": experiment_count,
            "experiments_passed": experiments_passed,
            "experiment_shortfall_count": shortfall_count,
        },
        "experiment_results": experiments,
    }


def relai_audit_from_baserun_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_baserun_portable_summary(report)
    findings: list[dict[str, Any]] = []
    for row in validated["experiment_results"]:
        if row["passed"]:
            continue
        key = row["experiment_key"]
        findings.append({
            "id": f"baserun_{key}"[:80],
            "kind": "risk",
            "pattern": f"baserun:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable baserun.experiment_rollup/v1 from baserun-ai Baserun experiment "
                "distill; no live Baserun traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "baserun_experiment_gap",
                "redacted_text": (
                    f"project={validated['project_slug'][:20]}; "
                    f"suite={validated['eval_suite_label'][:24]}; "
                    f"ws={validated['workspace_id'][:16]}; "
                    f"cases={row['cases_run']}/{row['cases_budget']}; "
                    f"lat_p95_ms={row['latency_p95_ms']}/{row['latency_ceiling_ms']}; "
                    f"cost_milli={row['cost_milli']}/{row['cost_cap_milli']}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.baserun-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"baserun portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.baserun-discover-import",
        "benchmark_id": (
            f"baserun:{validated['project_slug']}:{validated['workspace_id']}:"
            f"{validated['eval_suite_label']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Baserun per-experiment case coverage vs budget, latency p95 vs "
            "ceiling, and cost milli vs cap before ship — not AgentOps session steps, "
            "Langfuse score rows, or Braintrust autoeval grader rollups."
        ),
        "findings": findings,
    }