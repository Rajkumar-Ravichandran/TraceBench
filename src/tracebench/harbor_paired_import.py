"""Import paired Harbor-style trial exports into harness-benchmark JSON."""

from __future__ import annotations

from typing import Any

from .errors import InputError


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_measure(payload: Any, *, label: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise InputError(f"{label} must be an object")
    if not isinstance(payload.get("success"), bool):
        raise InputError(f"{label}.success must be a boolean")
    for key in ("cost_usd", "duration_seconds"):
        raw = payload.get(key)
        if not isinstance(raw, bool) and isinstance(raw, int | float):
            if raw < 0:
                raise InputError(f"{label}.{key} must be non-negative")
        else:
            raise InputError(f"{label}.{key} must be a number")
    return {
        "success": payload["success"],
        "cost_usd": float(payload["cost_usd"]),
        "duration_seconds": float(payload["duration_seconds"]),
    }


def load_harbor_paired_export(value: Any) -> dict[str, Any]:
    """Validate the portable Harbor paired export shape."""
    if not isinstance(value, dict):
        raise InputError("harbor paired export must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("harbor paired export schema_version must be 1")
    for key in ("benchmark_id", "benchmark", "model", "baseline", "candidate"):
        if not _text(value.get(key)):
            raise InputError(f"harbor paired export {key} must be a non-empty string")
    if value["baseline"] == value["candidate"]:
        raise InputError("baseline and candidate must differ")
    tasks = value.get("tasks")
    if not isinstance(tasks, list) or len(tasks) < 2:
        raise InputError("harbor paired export must contain at least two tasks")
    normalized_tasks: list[dict[str, Any]] = []
    seen_tasks: set[str] = set()
    baseline = value["baseline"]
    candidate = value["candidate"]
    for index, task in enumerate(tasks, start=1):
        where = f"harbor paired export task {index}"
        if not isinstance(task, dict) or not _text(task.get("id")):
            raise InputError(f"{where} needs a non-empty id")
        task_id = task["id"]
        if task_id in seen_tasks:
            raise InputError(f"duplicate harbor paired export task id {task_id!r}")
        seen_tasks.add(task_id)
        trials = task.get("trials")
        if not isinstance(trials, list) or len(trials) < 2:
            raise InputError(f"{where} must contain at least two trials")
        normalized_trials: list[dict[str, Any]] = []
        seen_trials: set[str] = set()
        for t_index, trial in enumerate(trials, start=1):
            t_where = f"{where} trial {t_index}"
            if not isinstance(trial, dict) or not _text(trial.get("replicate_id")):
                raise InputError(f"{t_where} needs replicate_id")
            replicate_id = trial["replicate_id"]
            if replicate_id in seen_trials:
                raise InputError(f"duplicate replicate_id {replicate_id!r} in {task_id}")
            seen_trials.add(replicate_id)
            if "baseline" not in trial or "candidate" not in trial:
                raise InputError(f"{t_where} must include baseline and candidate objects")
            normalized_trials.append({
                "replicate_id": replicate_id,
                baseline: _validate_measure(trial["baseline"], label=f"{t_where}.baseline"),
                candidate: _validate_measure(trial["candidate"], label=f"{t_where}.candidate"),
            })
        normalized_tasks.append({"id": task_id, "trials": normalized_trials})
    return {
        "schema_version": 1,
        "id": value["benchmark_id"],
        "benchmark": value["benchmark"],
        "model": value["model"],
        "baseline": baseline,
        "candidate": candidate,
        "tasks": normalized_tasks,
    }


def harbor_paired_to_harness_benchmark(export: dict[str, Any]) -> dict[str, Any]:
    """Return a harness-benchmark document from a validated harbor paired export."""
    validated = load_harbor_paired_export(export)
    return {
        "schema_version": 1,
        "id": validated["id"],
        "benchmark": validated["benchmark"],
        "model": validated["model"],
        "baseline": validated["baseline"],
        "candidate": validated["candidate"],
        "tasks": validated["tasks"],
    }