"""Import portable Harness² refinement rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_H2_SCHEMA = "harness2.refinement_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_COMPONENTS = frozenset({
    "system_prompt",
    "guardrails",
    "memory",
    "tool_guidance",
    "subagents",
    "skills",
    "scripts",
    "plugins",
})
_GAP_VERDICTS = frozenset({
    "probe_regression",
    "compose_rejected",
    "executor_error",
    "budget_exhausted",
    "inconclusive",
})


def load_harness2_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("harness2 portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("harness2 portable summary schema_version must be 1")
    report_schema = value.get("h2_schema", _H2_SCHEMA)
    if report_schema != _H2_SCHEMA:
        raise InputError(f"harness2 portable summary h2_schema must be {_H2_SCHEMA!r}")
    run_id = value.get("run_id")
    benchmark_label = value.get("benchmark_label")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("harness2 portable summary run_id must be a non-empty string")
    if not isinstance(benchmark_label, str) or not benchmark_label.strip():
        raise InputError("harness2 portable summary benchmark_label must be a non-empty string")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("harness2 portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("harness2 portable summary summary.gate_verdict must be pass or fail")
    for key in ("task_count", "adopted_tasks", "probe_regression_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"harness2 portable summary summary.{key} must be a non-negative int")
    task_count = summary["task_count"]
    adopted_tasks = summary["adopted_tasks"]
    probe_regressions = summary["probe_regression_count"]
    raw_tasks = value.get("task_results")
    if not isinstance(raw_tasks, list) or not raw_tasks:
        raise InputError("harness2 portable summary task_results must be a non-empty array")
    if len(raw_tasks) != task_count:
        raise InputError("harness2 portable summary task_results length must match summary.task_count")
    tasks: list[dict[str, Any]] = []
    seen: set[str] = set()
    adopted_seen = 0
    regression_seen = 0
    for index, row in enumerate(raw_tasks, start=1):
        where = f"harness2 portable summary task_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        component = row.get("component")
        adopted = row.get("adopted")
        probe_delta_pct = row.get("probe_delta_pct")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if component not in _COMPONENTS:
            raise InputError(f"{where} component must be one of {sorted(_COMPONENTS)!r}")
        if type(adopted) is not bool:
            raise InputError(f"{where} adopted must be a boolean")
        if type(probe_delta_pct) is not int:
            raise InputError(f"{where} probe_delta_pct must be an int")
        entry: dict[str, Any] = {
            "task_id": task_id.strip(),
            "component": component,
            "adopted": adopted,
            "probe_delta_pct": probe_delta_pct,
        }
        if adopted:
            adopted_seen += 1
            if probe_delta_pct < 0 or gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} adopted tasks require probe_delta_pct >= 0 and no gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict must be a Harness² gap verdict when adopted is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when adopted is false")
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()
            if gap_verdict == "probe_regression":
                regression_seen += 1
                if probe_delta_pct >= 0:
                    raise InputError(f"{where} probe_regression requires negative probe_delta_pct")
        tasks.append(entry)
    if adopted_seen != adopted_tasks:
        raise InputError("harness2 portable summary adopted_tasks must match adopted rows")
    if regression_seen != probe_regressions:
        raise InputError("harness2 portable summary probe_regression_count must match probe_regression rows")
    if gate_verdict == "pass" and adopted_tasks < task_count:
        raise InputError("harness2 portable summary gate_verdict pass requires all tasks adopted")
    return {
        "run_id": run_id.strip(),
        "benchmark_label": benchmark_label.strip(),
        "h2_schema": _H2_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "task_count": task_count,
            "adopted_tasks": adopted_tasks,
            "probe_regression_count": probe_regressions,
        },
        "task_results": tasks,
    }


def relai_audit_from_harness2_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_harness2_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["task_results"]:
        if row["adopted"]:
            continue
        gap = row["gap_verdict"]
        findings.append({
            "id": f"h2_{row['task_id']}_{gap}"[:80],
            "kind": "risk",
            "pattern": f"harness2:{gap}:{row['component']}",
            "confidence": "high" if gap == "probe_regression" else "medium",
            "mechanism": (
                "Portable harness2.refinement_rollup/v1 from Harness² propose–probe–compose "
                "distill; no Harness² executor or benchmarks run in TraceBench CI."
            ),
            "excerpts": [{
                "role": "gap_evidence",
                "redacted_text": (
                    f"task={row['task_id']}; component={row['component']}; "
                    f"delta_pct={row['probe_delta_pct']}; {gap}: {row['failure_summary'][:80]}"
                )[:200],
            }],
            "source": "tracebench.harness2-discover-import",
        })
    gate_open = (
        summary["gate_verdict"] == "pass"
        and summary["adopted_tasks"] == summary["task_count"]
        and summary["probe_regression_count"] == 0
        and not findings
    )
    return {
        "schema_version": 1,
        "producer": "tracebench.harness2-discover-import",
        "benchmark_id": f"harness2:{validated['benchmark_label']}:{validated['run_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest Harness² refinement regressions before adopting harness edits; "
            "pair with harness-import-harness2 for sequence benchmark scoring."
        ),
        "findings": findings[:_MAX_FINDINGS],
    }