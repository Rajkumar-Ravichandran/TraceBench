"""Import portable claw-eval Pass^3 summaries into RELAI-shaped discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24


def load_claw_eval_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("claw-eval portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("claw-eval portable summary schema_version must be 1")
    run_id = value.get("run_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("claw-eval portable summary run_id must be a non-empty string")
    benchmark_id = value.get("benchmark_id")
    if not isinstance(benchmark_id, str) or not benchmark_id.strip():
        raise InputError("claw-eval portable summary benchmark_id must be a non-empty string")
    harness = value.get("harness")
    if not isinstance(harness, str) or not harness.strip():
        raise InputError("claw-eval portable summary harness must be a non-empty string")
    rule = value.get("pass_cubed_rule", 3)
    if type(rule) is not int or rule < 2 or rule > 5:
        raise InputError("claw-eval portable summary pass_cubed_rule must be an int in [2, 5]")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("claw-eval portable summary summary must be an object")
    for key in ("total_tasks", "pass_cubed_failures"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"claw-eval portable summary summary.{key} must be a non-negative int")
    passes = summary.get("pass_cubed_passes")
    if passes is not None:
        if type(passes) is not int or passes < 0:
            raise InputError(
                "claw-eval portable summary summary.pass_cubed_passes must be a non-negative int when provided"
            )
        if passes + summary["pass_cubed_failures"] != summary["total_tasks"]:
            raise InputError("claw-eval portable summary pass_cubed counts must sum to total_tasks")
    task_results = value.get("task_results")
    if not isinstance(task_results, list) or not task_results:
        raise InputError("claw-eval portable summary task_results must be a non-empty array")
    if len(task_results) != summary["total_tasks"]:
        raise InputError("claw-eval portable summary task_results length must match summary.total_tasks")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(task_results, start=1):
        where = f"claw-eval portable summary task {index}"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        task_id = row.get("task_id")
        pass_cubed = row.get("pass_cubed")
        if not isinstance(task_id, str) or not task_id.strip():
            raise InputError(f"{where} task_id must be a non-empty string")
        if task_id in seen:
            raise InputError(f"duplicate task_id {task_id!r}")
        seen.add(task_id)
        if type(pass_cubed) is not bool:
            raise InputError(f"{where} pass_cubed must be a boolean")
        trial_count = row.get("trial_count", rule)
        if type(trial_count) is not int or trial_count < rule:
            raise InputError(f"{where} trial_count must be an int >= pass_cubed_rule")
        trial_successes = row.get("trial_successes")
        if type(trial_successes) is not int or not 0 <= trial_successes <= trial_count:
            raise InputError(f"{where} trial_successes must be an int in [0, trial_count]")
        if pass_cubed and trial_successes < rule:
            raise InputError(f"{where} pass_cubed true requires trial_successes >= pass_cubed_rule")
        if not pass_cubed and trial_successes >= rule:
            raise InputError(f"{where} pass_cubed false requires trial_successes < pass_cubed_rule")
        failure_reason = row.get("failure_reason")
        if failure_reason is not None and (
            not isinstance(failure_reason, str) or not failure_reason.strip()
        ):
            raise InputError(f"{where} failure_reason must be a non-empty string when provided")
        normalized.append({
            "task_id": task_id,
            "pass_cubed": pass_cubed,
            "trial_count": trial_count,
            "trial_successes": trial_successes,
            "failure_reason": failure_reason,
        })
    return {
        "run_id": run_id,
        "benchmark_id": benchmark_id,
        "harness": harness,
        "pass_cubed_rule": rule,
        "summary": summary,
        "task_results": normalized,
    }


def relai_audit_from_claw_eval_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_claw_eval_portable_summary(report)
    rule = validated["pass_cubed_rule"]
    failures = [row for row in validated["task_results"] if not row["pass_cubed"]]
    findings = []
    for row in failures[:_MAX_FINDINGS]:
        task_id = row["task_id"]
        detail = row.get("failure_reason") or (
            f"Pass^{rule} failed: {row['trial_successes']}/{row['trial_count']} trial successes"
        )
        findings.append({
            "id": task_id.replace("/", "_")[:80],
            "kind": "risk",
            "pattern": f"claw-eval-pass3:{validated['benchmark_id']}",
            "confidence": "high",
            "mechanism": (
                "Portable claw-eval Pass^3 summary import (offline); no claw-eval task runner in TraceBench CI."
            ),
            "excerpts": [{
                "role": "failure_evidence",
                "redacted_text": (
                    f"task={task_id}; harness={validated['harness']}; {detail[:110]}"
                ),
            }],
            "source": "tracebench.claw-eval-discover-import",
        })
    failed = validated["summary"]["pass_cubed_failures"]
    gate_status = "pass" if failed == 0 else "fail"
    return {
        "schema_version": 1,
        "producer": "tracebench.claw-eval-discover-import",
        "benchmark_id": f"{validated['benchmark_id']}:{validated['run_id']}",
        "gate_status": gate_status,
        "relai_discover_hint": (
            f"Pair with harness-benchmark pass_cubed block; full claw-eval bench stays outside CI."
        ),
        "findings": findings,
    }