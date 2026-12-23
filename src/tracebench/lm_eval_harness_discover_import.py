"""Import portable Eleuther lm-evaluation-harness task rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_LE_SCHEMA = "lm_eval_harness.task_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_GAP_VERDICTS = frozenset({
    "pass_rate_floor",
    "sample_shortfall",
    "task_missing",
    "inconclusive",
})


def load_lm_eval_harness_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("lm-eval harness portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("lm-eval harness portable summary schema_version must be 1")
    report_schema = value.get("le_schema", _LE_SCHEMA)
    if report_schema != _LE_SCHEMA:
        raise InputError(f"lm-eval harness portable summary le_schema must be {_LE_SCHEMA!r}")
    run_id = value.get("run_id")
    model_slug = value.get("model_slug")
    task_group = value.get("task_group")
    for label, field in (
        ("run_id", run_id),
        ("model_slug", model_slug),
        ("task_group", task_group),
    ):
        if not isinstance(field, str) or not field.strip():
            raise InputError(f"lm-eval harness portable summary {label} must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("lm-eval harness portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("lm-eval harness portable summary summary.gate_verdict must be pass or fail")
    min_pass_rate_milli = summary.get("min_pass_rate_milli", 850)
    if type(min_pass_rate_milli) is not int or min_pass_rate_milli < 0 or min_pass_rate_milli > 1000:
        raise InputError("lm-eval harness portable summary summary.min_pass_rate_milli must be 0-1000")
    for key in ("task_count", "tasks_passed", "coverage_shortfall_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"lm-eval harness portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    tasks_passed = summary["tasks_passed"]
    shortfall_count = summary["coverage_shortfall_count"]
    raw_rows = value.get("task_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("lm-eval harness portable summary task_results must be a non-empty array")
    if len(raw_rows) != task_count:
        raise InputError("lm-eval harness portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    passed_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"lm-eval harness portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_key = row.get("task_key")
        samples_required = row.get("samples_required")
        samples_observed = row.get("samples_observed")
        pass_count = row.get("pass_count")
        pass_rate_milli = row.get("pass_rate_milli")
        passed = row.get("passed")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_key, str) or not task_key.strip():
            raise InputError(f"{where} task_key must be a non-empty string")
        if task_key in seen:
            raise InputError(f"duplicate task_key {task_key!r}")
        seen.add(task_key)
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
            raise InputError(f"{where} passed must match lm-eval harness task coverage contract")
        if passed:
            passed_seen += 1
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} passed tasks must not include gap fields")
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
            "task_key": task_key.strip(),
            "samples_required": samples_required,
            "samples_observed": samples_observed,
            "pass_count": pass_count,
            "pass_rate_milli": pass_rate_milli,
            "passed": passed,
        }
        if not passed:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        tasks.append(entry)
    if passed_seen != tasks_passed:
        raise InputError("lm-eval harness portable summary tasks_passed must match passed task rows")
    expected_shortfall = task_count - tasks_passed
    if shortfall_count != expected_shortfall:
        raise InputError("lm-eval harness portable summary coverage_shortfall_count must equal failed tasks")
    should_fail = tasks_passed != task_count
    if gate_verdict == "pass" and (should_fail or shortfall_count > 0):
        raise InputError("lm-eval harness portable summary gate_verdict pass requires every task covered")
    if gate_verdict == "fail" and not should_fail:
        raise InputError("lm-eval harness portable summary gate_verdict fail requires task gaps")
    return {
        "run_id": run_id.strip(),
        "model_slug": model_slug.strip(),
        "task_group": task_group.strip(),
        "le_schema": _LE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_pass_rate_milli": min_pass_rate_milli,
            "task_count": task_count,
            "tasks_passed": tasks_passed,
            "coverage_shortfall_count": shortfall_count,
        },
        "task_results": tasks,
    }


def relai_audit_from_lm_eval_harness_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_lm_eval_harness_portable_summary(report)
    findings: list[dict[str, Any]] = []
    floor = validated["summary"]["min_pass_rate_milli"]
    for row in validated["task_results"]:
        if row["passed"]:
            continue
        key = row["task_key"]
        findings.append({
            "id": f"le_{key}"[:80],
            "kind": "risk",
            "pattern": f"lm_eval_harness:{row['gap_verdict']}:{key}",
            "confidence": "high",
            "mechanism": (
                "Portable lm_eval_harness.task_rollup/v1 from Eleuther lm-evaluation-harness results distill; "
                "no live lm_eval runner traffic in TraceBench CI."
            ),
            "excerpts": [{
                "role": "harness_task_gap",
                "redacted_text": (
                    f"model={validated['model_slug']}; group={validated['task_group']}; "
                    f"rate={row['pass_rate_milli']}/{floor}; "
                    f"n={row['pass_count']}/{row['samples_observed']}; {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.lm-eval-harness-discover-import",
        })
    gate_open = validated["summary"]["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"lm-eval harness portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.lm-eval-harness-discover-import",
        "benchmark_id": (
            f"lm_eval_harness:{validated['model_slug']}:{validated['task_group']}:{validated['run_id']}"
        ),
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest lm-evaluation-harness per-task coverage before ship; "
            "each few-shot task needs full doc window and metric floor — not one headline benchmark."
        ),
        "findings": findings,
    }