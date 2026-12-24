"""Import portable DSPy program-module rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_DSPY_SCHEMA = "dspy.program_module_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "score_shortfall",
    "metric_miss_spike",
    "bootstrap_ceiling",
    "inconclusive",
})


def load_dspy_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("dspy portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("dspy portable summary schema_version must be 1")
    report_schema = value.get("dspy_schema", _DSPY_SCHEMA)
    if report_schema != _DSPY_SCHEMA:
        raise InputError(
            f"dspy portable summary dspy_schema must be {_DSPY_SCHEMA!r}"
        )
    run_id = value.get("run_id")
    program_id = value.get("program_id")
    optimizer = value.get("optimizer")
    lm_profile = value.get("lm_profile")
    for label, field in (
        ("run_id", run_id),
        ("program_id", program_id),
        ("optimizer", optimizer),
        ("lm_profile", lm_profile),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"dspy portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("dspy portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("dspy portable summary summary.gate_verdict must be pass or fail")
    max_metric_misses = summary.get("max_metric_misses", 0)
    max_bootstrap_fails = summary.get("max_bootstrap_fails", 2)
    if type(max_metric_misses) is not int or max_metric_misses < 0:
        raise InputError(
            "dspy portable summary summary.max_metric_misses must be a non-negative int"
        )
    if type(max_bootstrap_fails) is not int or max_bootstrap_fails < 0:
        raise InputError(
            "dspy portable summary summary.max_bootstrap_fails must be a non-negative int"
        )
    for key in ("module_count", "modules_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"dspy portable summary summary.{key} must be a non-negative int")
    module_count = summary["module_count"]
    modules_passed = summary["modules_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("module_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("dspy portable summary module_results must be a non-empty array")
    if len(raw_rows) != module_count:
        raise InputError(
            "dspy portable summary module_results length must match summary.module_count"
        )
    modules: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"dspy portable summary module_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        module_key = row.get("module_key")
        examples_required = row.get("examples_required")
        examples_scored = row.get("examples_scored")
        metric_misses = row.get("metric_misses")
        bootstrap_fails = row.get("bootstrap_fails")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(module_key, str) or not module_key.strip():
            raise InputError(f"{where} module_key must be a non-empty string")
        if module_key in seen:
            raise InputError(f"duplicate module_key {module_key!r}")
        seen.add(module_key)
        if type(examples_required) is not int or examples_required < 1:
            raise InputError(f"{where} examples_required must be a positive int")
        if type(examples_scored) is not int or examples_scored < 0:
            raise InputError(f"{where} examples_scored must be a non-negative int")
        if type(metric_misses) is not int or metric_misses < 0:
            raise InputError(f"{where} metric_misses must be a non-negative int")
        if type(bootstrap_fails) is not int or bootstrap_fails < 0:
            raise InputError(f"{where} bootstrap_fails must be a non-negative int")
        if examples_scored > examples_required:
            raise InputError(f"{where} examples_scored cannot exceed examples_required")
        if passed is not True and passed is not False:
            raise InputError(f"{where} passed must be a boolean")
        should_pass = (
            examples_scored == examples_required
            and metric_misses <= max_metric_misses
            and bootstrap_fails <= max_bootstrap_fails
        )
        if passed != should_pass:
            raise InputError(f"{where} passed must match dspy program-module compile/eval contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed modules must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when passed is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when passed is false")
            if gap_verdict == "score_shortfall" and examples_scored >= examples_required:
                raise InputError(
                    f"{where} score_shortfall requires examples_scored < examples_required"
                )
            if gap_verdict == "metric_miss_spike" and metric_misses <= max_metric_misses:
                raise InputError(
                    f"{where} metric_miss_spike requires metric_misses above max_metric_misses"
                )
            if gap_verdict == "bootstrap_ceiling" and bootstrap_fails <= max_bootstrap_fails:
                raise InputError(
                    f"{where} bootstrap_ceiling requires bootstrap_fails above max_bootstrap_fails"
                )
        entry: dict[str, Any] = {
            "module_key": module_key.strip(),
            "examples_required": examples_required,
            "examples_scored": examples_scored,
            "metric_misses": metric_misses,
            "bootstrap_fails": bootstrap_fails,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        modules.append(entry)
    if passed_seen != modules_passed:
        raise InputError("dspy portable summary modules_passed must match passed module rows")
    expected_shortfall = module_count - modules_passed
    if shortfall_count != expected_shortfall:
        raise InputError("dspy portable summary coverage_shortfall_count must equal failed modules")
    should_fail = modules_passed != module_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("dspy portable summary gate_verdict pass requires every program module covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("dspy portable summary gate_verdict fail requires program-module gaps")
    return {
        "run_id": run_id.strip(),
        "program_id": program_id.strip(),
        "optimizer": optimizer.strip(),
        "lm_profile": lm_profile.strip(),
        "dspy_schema": _DSPY_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "max_metric_misses": max_metric_misses,
            "max_bootstrap_fails": max_bootstrap_fails,
            "module_count": module_count,
            "modules_passed": modules_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "module_results": modules,
    }


def relai_audit_from_dspy_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_dspy_portable_summary(report)
    findings: list[dict[str, Any]] = []
    max_metric = validated["summary"]["max_metric_misses"]
    max_bootstrap = validated["summary"]["max_bootstrap_fails"]
    for row in validated["module_results"]:
        if row["passed"]:
            continue
        key = row["module_key"]
        findings.append({
            "id": f"dspy_{key}"[:80],
            "kind": "risk",
            "pattern": f"dspy:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable dspy.program_module_rollup/v1 from DSPy compile/eval run distill; "
                "no live dspy traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "program_module_gap",
                "redacted_text": (
                    f"program={validated['program_id']}; optimizer={validated['optimizer']}; "
                    f"lm_profile={validated['lm_profile'][:24]}; "
                    f"examples={row['examples_scored']}/{row['examples_required']}; "
                    f"metric_miss={row['metric_misses']}/{max_metric}; "
                    f"bootstrap_fail={row['bootstrap_fails']}/{max_bootstrap}; "
                    f"{row['failure_summary'][:60]}"
                )[:200],
            }],
            "source": "tracebench.dspy-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(
            f"dspy portable summary produced more than {_MAX_FINDINGS} discover findings"
        )
    return {
        "schema_version": 1,
        "producer": "tracebench.dspy-discover-import",
        "benchmark_id": (
            f"dspy:{validated['program_id']}:{validated['optimizer']}:"
            f"{validated['lm_profile']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest DSPy per-module compile/eval coverage before ship; "
            "each program module needs full example scoring budget, zero metric-miss spike, "
            "and bootstrap ceiling — not LlamaIndex retrieval steps, LangGraph node interrupts, "
            "or AutoGen chat turns."
        ),
        "findings": findings,
    }