"""Import completed Harness² sweep summaries into a TraceBench sequence benchmark."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .errors import InputError


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"Harness² {label} must be a non-empty string")
    return value


def _measure(value: Any, label: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or not math.isfinite(value)
        or value < 0
    ):
        raise InputError(f"Harness² {label} must be a finite non-negative number")
    return float(value)


def _lineage_identifier(value: Any, label: str) -> str:
    text = _text(value, label)
    if len(text) > 80 or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", text) is None:
        raise InputError(f"Harness² {label} must be a short identifier")
    return text


def _stage_lineage(value: Any, label: str) -> list[dict[str, Any]]:
    """Keep bounded stage metadata; do not copy free-text notes or errors."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise InputError(f"Harness² {label} stages must be an array")
    safe_stages: list[dict[str, Any]] = []
    for index, stage in enumerate(value, start=1):
        where = f"{label} stage {index}"
        if not isinstance(stage, dict):
            raise InputError(f"Harness² {where} must be an object")
        safe_stage: dict[str, Any] = {
            "label": _lineage_identifier(stage.get("label"), f"{where} label")
        }
        if "dim" in stage:
            safe_stage["dim"] = _lineage_identifier(stage["dim"], f"{where} dim")
        for key in ("fell_back", "kept_base", "execution_failed", "cached"):
            if key in stage:
                if not isinstance(stage[key], bool):
                    raise InputError(f"Harness² {where} {key} must be a boolean")
                safe_stage[key] = stage[key]
        if "attempts" in stage:
            attempts = stage["attempts"]
            if type(attempts) is not int or attempts < 0:
                raise InputError(f"Harness² {where} attempts must be a non-negative integer")
            safe_stage["attempts"] = attempts
        if "usd" in stage:
            safe_stage["usd"] = _measure(stage["usd"], f"{where} usd")
        safe_stages.append(safe_stage)
    return safe_stages


def _fallback_labels(value: Any, label: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise InputError(f"Harness² {label} fell_back must be an array")
    return [_lineage_identifier(item, f"{label} fallback label") for item in value]


def harness2_summaries_to_sequence_benchmark(
    summaries: list[dict[str, Any]],
    *,
    benchmark_id: str,
    benchmark: str,
    model: str,
    baseline: str,
    candidate: str,
) -> dict[str, Any]:
    """Convert one completed Harness² summary per task into paired sequence input.

    Inputs are TraceBench import records assembled from Harness² output. Harness²
    does not define this combined schema. The experiment identity must match across
    records. Caller-supplied measurements must be attached to selected final labels.
    Repository clusters must be independent by benchmark design.
    """
    for key, value in (
        ("benchmark_id", benchmark_id),
        ("benchmark", benchmark),
        ("model", model),
        ("baseline", baseline),
        ("candidate", candidate),
    ):
        _text(value, key)
    if baseline == candidate:
        raise InputError("Harness² baseline and candidate names must differ")
    if not isinstance(summaries, list) or len(summaries) < 4:
        raise InputError("Harness² import needs at least four task summaries from two repositories")

    lineage: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str]] = set()
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = {}
    task_fingerprints: dict[str, str] = {}
    fingerprint_tasks: dict[str, str] = {}
    seen_evidence_references: set[str] = set()
    experiment_identity: dict[str, Any] | None = None
    for index, summary in enumerate(summaries, start=1):
        where = f"summary {index}"
        if not isinstance(summary, dict):
            raise InputError(f"Harness² {where} must be an object")
        task_id = _text(summary.get("task_id"), f"{where} task_id")
        source_repository = _text(summary.get("repository_id"), f"{where} repository_id")
        task_fingerprint = _text(summary.get("task_fingerprint"), f"{where} task_fingerprint")
        if task_id in task_fingerprints and task_fingerprints[task_id] != task_fingerprint:
            raise InputError(f"Harness² task {task_id!r} has different content fingerprints")
        if task_fingerprint in fingerprint_tasks and fingerprint_tasks[task_fingerprint] != task_id:
            raise InputError("Harness² task fingerprint is reused by a different task id")
        task_fingerprints[task_id] = task_fingerprint
        fingerprint_tasks[task_fingerprint] = task_id
        identity = summary.get("experiment")
        if not isinstance(identity, dict):
            raise InputError(f"Harness² {where} needs an experiment identity object")
        for identity_key in ("benchmark", "model", "executor", "subset", "k", "tag"):
            if identity_key not in identity:
                raise InputError(f"Harness² {where} experiment identity needs {identity_key}")
            raw_identity = identity[identity_key]
            valid_identity = (
                (identity_key == "k" and type(raw_identity) is int and raw_identity >= 1)
                or (identity_key != "k" and isinstance(raw_identity, str) and bool(raw_identity.strip()))
            )
            if not valid_identity:
                raise InputError(f"Harness² {where} experiment {identity_key} must not be empty")
        if identity.get("model") != model or identity.get("benchmark") != benchmark:
            raise InputError(f"Harness² {where} experiment benchmark and model must match CLI values")
        if experiment_identity is None:
            experiment_identity = identity
        elif identity != experiment_identity:
            raise InputError(f"Harness² {where} experiment identity does not match earlier summaries")
        sequence_seed = summary.get("seed")
        if type(sequence_seed) is not int or sequence_seed < 0:
            raise InputError(f"Harness² {where} seed must be a non-negative integer")
        task_key = (source_repository, sequence_seed, task_id)
        if task_key in seen:
            raise InputError(f"Harness² duplicate task_id {task_id!r}")
        seen.add(task_key)
        if summary.get("status") != "ok":
            raise InputError(f"Harness² {where} status must be 'ok'; partial runs cannot be paired")
        modes = summary.get("modes")
        if not isinstance(modes, dict) or baseline not in modes or candidate not in modes:
            raise InputError(f"Harness² {where} must contain both requested modes")
        selections = summary.get("selections")
        if not isinstance(selections, dict):
            raise InputError(f"Harness² {where} selections must be an object")
        measurements = summary.get("measurements")
        if not isinstance(measurements, dict):
            raise InputError(f"Harness² {where} needs measurements keyed by selected run label")
        result: dict[str, dict[str, Any]] = {}
        mode_lineage: dict[str, Any] = {}
        for mode in (baseline, candidate):
            record = modes[mode]
            if not isinstance(record, dict) or record.get("ok") is not True:
                raise InputError(f"Harness² {where} mode {mode!r} did not complete")
            selection = selections.get(mode)
            if not isinstance(selection, dict) or selection.get("ok") is not True:
                raise InputError(f"Harness² {where} mode {mode!r} has no successful selection")
            run_label = _lineage_identifier(selection.get("chosen_label"), f"{where} {mode} chosen_label")
            finals = record.get("finals")
            if not isinstance(finals, list):
                raise InputError(f"Harness² {where} mode {mode!r} finals must be an array")
            final_labels = [
                _lineage_identifier(label, f"{where} {mode} final label") for label in finals
            ]
            if len(final_labels) != len(set(final_labels)) or run_label not in final_labels:
                raise InputError(f"Harness² {where} selected label for {mode!r} must be one of its final runs")
            metric = measurements.get(run_label)
            if not isinstance(metric, dict) or not isinstance(metric.get("success"), bool):
                raise InputError(f"Harness² {where} needs success, cost_usd, and duration_seconds for {run_label!r}")
            evidence = metric.get("evidence")
            if not isinstance(evidence, dict):
                raise InputError(f"Harness² {where} measurement {run_label!r} needs verifier evidence")
            verifier = _text(evidence.get("verifier"), f"{where} {run_label} evidence verifier")
            evidence_ref = _text(evidence.get("reference"), f"{where} {run_label} evidence reference")
            parsed_reference = urlsplit(evidence_ref)
            if (
                parsed_reference.scheme != "artifact"
                or not parsed_reference.netloc
                or not parsed_reference.path.strip("/")
                or any(char.isspace() for char in evidence_ref)
            ):
                raise InputError(f"Harness² {where} evidence reference must be a unique artifact:// URI")
            if evidence_ref in seen_evidence_references:
                raise InputError(f"Harness² evidence reference {evidence_ref!r} is reused")
            seen_evidence_references.add(evidence_ref)
            safe_stages = _stage_lineage(record.get("stages", []), f"{where} mode {mode!r}")
            fell_back = _fallback_labels(record.get("fell_back", []), f"{where} mode {mode!r}")
            if any("fell_back" in stage for stage in safe_stages):
                expected_fallbacks = [
                    stage["label"] for stage in safe_stages if stage.get("fell_back") is True
                ]
                if fell_back != expected_fallbacks:
                    raise InputError(
                        f"Harness² {where} mode {mode!r} fallback labels do not match its stages"
                    )
            result[mode] = {
                "success": metric["success"],
                "cost_usd": _measure(metric.get("cost_usd"), f"{where} {run_label} cost_usd"),
                "duration_seconds": _measure(metric.get("duration_seconds"), f"{where} {run_label} duration_seconds"),
            }
            mode_lineage[mode] = {
                "chosen_label": run_label,
                "measurement_evidence": {"verifier": verifier, "reference": evidence_ref},
                "finals": final_labels,
                "stages": safe_stages,
                "fell_back": fell_back,
            }
        lineage.append(
            {
                "repository_id": source_repository,
                "seed": sequence_seed,
                "task_id": task_id,
                "task_fingerprint": task_fingerprint,
                "modes": mode_lineage,
            }
        )
        grouped.setdefault((source_repository, sequence_seed), []).append({"id": task_id, **result})

    repository_ids = {repository for repository, _ in grouped}
    if len(repository_ids) < 2 or any(len(rows) < 2 for rows in grouped.values()):
        raise InputError("Harness² import needs at least two repositories with two tasks each")
    task_orders: dict[str, tuple[str, ...]] = {}
    for (source_repository, _), rows in grouped.items():
        order = tuple(row["id"] for row in rows)
        if source_repository in task_orders and task_orders[source_repository] != order:
            raise InputError(
                f"Harness² sequences for repository {source_repository!r} "
                "must use the same ordered tasks"
            )
        task_orders[source_repository] = order

    return {
        "schema_version": 1,
        "id": benchmark_id,
        "benchmark": benchmark,
        "model": model,
        "baseline": baseline,
        "candidate": candidate,
        "max_success_loss_pp": 0,
        "sequences": [
            {
                "id": f"{source_repository}-harness2-{seed}",
                "repository_id": source_repository,
                "seed": seed,
                "tasks": rows,
            }
            for (source_repository, seed), rows in sorted(grouped.items())
        ],
        "source": {
            "format": "TraceBench Harness² import manifest",
            "experiment": experiment_identity,
            "evidence_warning": (
                "Stage and selection records describe harness behavior. They do not prove task correctness. "
                "Success, cost, and duration are caller-supplied measurements and require independent verifiers."
            ),
            "lineage": lineage,
        },
    }


def load_harness2_summaries(paths: list[str | Path]) -> list[dict[str, Any]]:
    """Read Harness² summary.json files without following symlinks."""
    summaries = []
    for raw_path in paths:
        path = Path(raw_path)
        try:
            if path.is_symlink() or not path.is_file():
                raise InputError(f"Harness² summary must be a regular file: {path}")
            if path.stat().st_size > 25 * 1024 * 1024:
                raise InputError(f"Harness² summary exceeds 25 MiB: {path}")
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise InputError(f"cannot read Harness² summary {path}: {exc}") from exc
        if not isinstance(value, dict):
            raise InputError(f"Harness² summary must be a JSON object: {path}")
        summaries.append(value)
    return summaries
