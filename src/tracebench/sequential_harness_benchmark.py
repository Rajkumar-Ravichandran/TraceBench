"""Evaluate paired adaptive-harness runs over ordered task sequences."""

from __future__ import annotations

import html
import json
import math
import random
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .privacy import redact

_MAX_INPUT_BYTES = 25 * 1024 * 1024
_MEASURES = ("success_rate", "cost_usd", "duration_seconds")


def _text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _number(value: Any, label: str) -> None:
    try:
        valid = (
            not isinstance(value, bool)
            and isinstance(value, int | float)
            and math.isfinite(value)
            and value >= 0
        )
    except (OverflowError, TypeError, ValueError):
        valid = False
    if not valid:
        raise InputError(f"{label} must be a finite non-negative number")


def _validate(value: Any) -> None:
    if not isinstance(value, dict):
        raise InputError("sequential harness benchmark must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("sequential harness benchmark schema_version must be 1")
    for key in ("id", "benchmark", "model", "baseline", "candidate"):
        if not _text(value.get(key)):
            raise InputError(f"sequential harness benchmark {key} must be a non-empty string")
    if value["baseline"] == value["candidate"]:
        raise InputError("baseline and candidate must have different names")
    margin = value.get("max_success_loss_pp", 0)
    try:
        valid_margin = (
            not isinstance(margin, bool)
            and isinstance(margin, int | float)
            and math.isfinite(margin)
            and 0 <= margin <= 100
        )
    except (OverflowError, TypeError, ValueError):
        valid_margin = False
    if not valid_margin:
        raise InputError("max_success_loss_pp must be a finite number from 0 to 100")

    sequences = value.get("sequences")
    if not isinstance(sequences, list) or len(sequences) < 2:
        raise InputError("benchmark must contain at least two paired task sequences")
    sequence_ids: set[str] = set()
    seeds_by_repo: dict[str, set[str]] = {}
    task_order_by_repo: dict[str, list[str]] = {}
    repo_ids: set[str] = set()
    task_count: int | None = None
    for sequence_index, sequence in enumerate(sequences, start=1):
        where = f"sequence {sequence_index}"
        if not isinstance(sequence, dict):
            raise InputError(f"{where} must be an object")
        for key in ("id", "repository_id"):
            if not _text(sequence.get(key)):
                raise InputError(f"{where} needs a non-empty {key}")
        if sequence["id"] in sequence_ids:
            raise InputError(f"duplicate sequence id {sequence['id']!r}")
        sequence_ids.add(sequence["id"])
        repo_id = sequence["repository_id"]
        repo_ids.add(repo_id)
        seed = sequence.get("seed")
        if not (
            (type(seed) is int and seed >= 0)
            or (isinstance(seed, str) and seed.strip())
        ):
            raise InputError(f"{where} seed must be a non-negative integer or non-empty string")
        seed_key = str(seed)
        seeds = seeds_by_repo.setdefault(repo_id, set())
        if seed_key in seeds:
            raise InputError(f"repository {repo_id!r} has duplicate sequence seed {seed_key!r}")
        seeds.add(seed_key)

        tasks = sequence.get("tasks")
        if not isinstance(tasks, list) or len(tasks) < 2:
            raise InputError(f"{where} must contain at least two ordered tasks")
        if task_count is None:
            task_count = len(tasks)
        elif task_count != len(tasks):
            raise InputError("all task sequences must have the same number of positions")
        task_order: list[str] = []
        for position, task in enumerate(tasks, start=1):
            task_where = f"{where} position {position}"
            if not isinstance(task, dict) or not _text(task.get("id")):
                raise InputError(f"{task_where} needs a non-empty task id")
            task_order.append(task["id"])
            for harness in (value["baseline"], value["candidate"]):
                result = task.get(harness)
                if not isinstance(result, dict):
                    raise InputError(f"{task_where} needs a result for {harness!r}")
                if type(result.get("success")) is not bool:
                    raise InputError(f"{task_where} {harness!r} success must be a boolean")
                _number(result.get("cost_usd"), f"{task_where} {harness!r} cost_usd")
                _number(
                    result.get("duration_seconds"),
                    f"{task_where} {harness!r} duration_seconds",
                )
        if len(set(task_order)) != len(task_order):
            raise InputError(f"{where} must not repeat task IDs")
        previous_order = task_order_by_repo.setdefault(repo_id, task_order)
        if previous_order != task_order:
            raise InputError(
                f"sequences for repository {repo_id!r} must use the same ordered task IDs"
            )
    if len(repo_ids) < 2:
        raise InputError("benchmark needs at least two independent repository clusters")


def load_sequential_harness_benchmark(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise InputError("benchmark input must be a regular file, not a symlink")
        if source.stat().st_size > _MAX_INPUT_BYTES:
            raise InputError(f"benchmark exceeds the {_MAX_INPUT_BYTES}-byte input limit")
        text = source.read_text(encoding="utf-8")
        if len(text.encode("utf-8")) > _MAX_INPUT_BYTES:
            raise InputError(f"benchmark exceeds the {_MAX_INPUT_BYTES}-byte input limit")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except JSONNestingError as exc:
        raise InputError(f"benchmark contains {exc}") from exc
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        RecursionError,
    ) as exc:
        raise InputError(f"cannot read sequential harness benchmark {source}: {exc}") from exc
    _validate(value)
    return value


def _value(result: dict[str, Any], measure: str) -> float:
    if measure == "success_rate":
        return 100.0 if result["success"] else 0.0
    return float(result["cost_usd"] if measure == "cost_usd" else result["duration_seconds"])


def _sequence_value(
    sequence: dict[str, Any], harness: str, measure: str, *, position: int | None, prefix: int | None
) -> float:
    if position is not None:
        rows = [sequence["tasks"][position]]
    elif prefix is not None:
        rows = sequence["tasks"][:prefix]
    else:
        rows = sequence["tasks"]
    return sum(_value(row[harness], measure) for row in rows) / len(rows)


def _cluster_value(
    sequences: list[dict[str, Any]],
    harness: str,
    measure: str,
    *,
    position: int | None,
    prefix: int | None,
) -> float:
    return sum(
        _sequence_value(sequence, harness, measure, position=position, prefix=prefix)
        for sequence in sequences
    ) / len(sequences)


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] * (1 - (index - lower)) + ordered[upper] * (index - lower)


def _effect_interval(
    by_repo: dict[str, list[dict[str, Any]]],
    measure: str,
    *,
    position: int | None,
    prefix: int | None,
    baseline: str,
    candidate: str,
    draws: int,
    rng: random.Random,
) -> tuple[float, float]:
    repository_ids = sorted(by_repo)
    effects: list[float] = []
    for _ in range(draws):
        draw = []
        for repo_id in (rng.choice(repository_ids) for _ in repository_ids):
            sequences = by_repo[repo_id]
            sampled = [rng.choice(sequences) for _ in sequences]
            base = _cluster_value(
                sampled, baseline, measure, position=position, prefix=prefix
            )
            cand = _cluster_value(
                sampled, candidate, measure, position=position, prefix=prefix
            )
            draw.append(cand - base)
        effects.append(sum(draw) / len(draw))
    return _percentile(effects, 0.025), _percentile(effects, 0.975)


def _scope_report(
    by_repo: dict[str, list[dict[str, Any]]],
    *,
    position: int | None,
    prefix: int | None,
    baseline: str,
    candidate: str,
    draws: int,
    rng: random.Random,
) -> dict[str, Any]:
    strategies = {baseline: {}, candidate: {}}
    effects = {}
    for measure in _MEASURES:
        for harness in (baseline, candidate):
            values = [
                _cluster_value(
                    sequences, harness, measure, position=position, prefix=prefix
                )
                for sequences in by_repo.values()
            ]
            strategies[harness][measure] = round(sum(values) / len(values), 6)
        estimate = strategies[candidate][measure] - strategies[baseline][measure]
        lower, upper = _effect_interval(
            by_repo,
            measure,
            position=position,
            prefix=prefix,
            baseline=baseline,
            candidate=candidate,
            draws=draws,
            rng=rng,
        )
        effects[measure] = {
            "candidate_minus_baseline": round(estimate, 6),
            "lower_95": round(lower, 6),
            "upper_95": round(upper, 6),
            "unit": "percentage_points" if measure == "success_rate" else (
                "USD_per_task" if measure == "cost_usd" else "seconds_per_task"
            ),
        }
    return {"strategies": strategies, "paired_effects": effects}


def evaluate_sequential_harness_benchmark(
    benchmark: dict[str, Any], *, bootstrap_draws: int = 2_000, seed: int = 42
) -> dict[str, Any]:
    _validate(benchmark)
    if (
        isinstance(bootstrap_draws, bool)
        or not isinstance(bootstrap_draws, int)
        or bootstrap_draws < 100
    ):
        raise InputError("bootstrap draws must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise InputError("bootstrap seed must be an integer")

    baseline = benchmark["baseline"]
    candidate = benchmark["candidate"]
    by_repo: dict[str, list[dict[str, Any]]] = {}
    for sequence in benchmark["sequences"]:
        by_repo.setdefault(sequence["repository_id"], []).append(sequence)
    by_repo = {
        repo_id: sorted(rows, key=lambda row: str(row["seed"]))
        for repo_id, rows in by_repo.items()
    }
    task_count = len(benchmark["sequences"][0]["tasks"])
    rng = random.Random(seed)
    overall = _scope_report(
        by_repo,
        position=None,
        prefix=None,
        baseline=baseline,
        candidate=candidate,
        draws=bootstrap_draws,
        rng=rng,
    )
    positions: list[dict[str, Any]] = []
    cumulative: list[dict[str, Any]] = []
    for position in range(task_count):
        positions.append({
            "position": position + 1,
            **_scope_report(
                by_repo,
                position=position,
                prefix=None,
                baseline=baseline,
                candidate=candidate,
                draws=bootstrap_draws,
                rng=rng,
            ),
        })
        cumulative.append({
            "through_position": position + 1,
            **_scope_report(
                by_repo,
                position=None,
                prefix=position + 1,
                baseline=baseline,
                candidate=candidate,
                draws=bootstrap_draws,
                rng=rng,
            ),
        })

    success_effect = overall["paired_effects"]["success_rate"]
    margin = float(benchmark.get("max_success_loss_pp", 0))
    if success_effect["lower_95"] >= -margin:
        quality_status = "pass"
    elif success_effect["upper_95"] < -margin:
        quality_status = "fail"
    else:
        quality_status = "inconclusive"
    cost_effect = overall["paired_effects"]["cost_usd"]
    if cost_effect["upper_95"] < 0:
        cost_status = "lower_cost_supported"
    elif cost_effect["lower_95"] > 0:
        cost_status = "higher_cost_supported"
    else:
        cost_status = "inconclusive"

    report = {
        "benchmark_id": benchmark["id"],
        "benchmark": benchmark["benchmark"],
        "model": benchmark["model"],
        "baseline": baseline,
        "candidate": candidate,
        "counts": {
            "repository_clusters": len(by_repo),
            "sequences": len(benchmark["sequences"]),
            "tasks_per_sequence": task_count,
        },
        "aggregation": "Equal repository weight; equal sequence weight within each repository; task means within each sequence.",
        "overall": overall,
        "position_results": positions,
        "cumulative_results": cumulative,
        "guardrails": {
            "success_non_inferiority": {
                "status": quality_status,
                "allowed_loss_pp": margin,
                "candidate_minus_baseline": success_effect["candidate_minus_baseline"],
                "lower_95": success_effect["lower_95"],
                "upper_95": success_effect["upper_95"],
            },
            "cost_direction": {
                "status": cost_status,
                "candidate_minus_baseline_usd_per_task": cost_effect["candidate_minus_baseline"],
                "lower_95": cost_effect["lower_95"],
                "upper_95": cost_effect["upper_95"],
            },
        },
        "uncertainty": {
            "method": "Hierarchical paired bootstrap: resample repository clusters, then paired task sequences within each sampled repository.",
            "draws": bootstrap_draws,
            "seed": seed,
            "limits": [
                "Intervals describe the supplied repository clusters and task sequences.",
                "A small number of independent repositories gives unstable intervals.",
                "Success, cost, and time do not establish semantic answer quality by themselves.",
                "The evaluator does not run a model, controller, verifier, or repository task.",
            ],
        },
    }
    return redact(report)


def render_sequential_harness_html(report: dict[str, Any]) -> str:
    baseline = html.escape(report["baseline"])
    candidate = html.escape(report["candidate"])

    def effect_text(row: dict[str, Any], measure: str) -> str:
        effect = row["paired_effects"][measure]
        return (
            f"{effect['candidate_minus_baseline']:.3f} "
            f"[{effect['lower_95']:.3f}, {effect['upper_95']:.3f}]"
        )

    overall_rows = "".join(
        f"<tr><th scope=\"row\">{html.escape(name)}</th>"
        + "".join(f"<td>{report['overall']['strategies'][name][metric]:.3f}</td>" for metric in _MEASURES)
        + "</tr>"
        for name in (report["baseline"], report["candidate"])
    )
    position_rows = "".join(
        f"<tr><th scope=\"row\">{row['position']}</th>"
        + f"<td>{row['strategies'][report['baseline']]['success_rate']:.1f}%</td>"
        + f"<td>{row['strategies'][report['candidate']]['success_rate']:.1f}%</td>"
        + f"<td>{row['strategies'][report['baseline']]['cost_usd']:.3f}</td>"
        + f"<td>{row['strategies'][report['candidate']]['cost_usd']:.3f}</td></tr>"
        for row in report["position_results"]
    )
    position_effect_rows = "".join(
        f"<tr><th scope=\"row\">{row['position']}</th>"
        f"<td>{html.escape(effect_text(row, 'success_rate'))}</td>"
        f"<td>{html.escape(effect_text(row, 'cost_usd'))}</td></tr>"
        for row in report["position_results"]
    )
    cumulative_rows = "".join(
        f"<tr><th scope=\"row\">{row['through_position']}</th>"
        + f"<td>{row['strategies'][report['baseline']]['success_rate']:.1f}%</td>"
        + f"<td>{row['strategies'][report['candidate']]['success_rate']:.1f}%</td>"
        + f"<td>{row['strategies'][report['baseline']]['cost_usd']:.3f}</td>"
        + f"<td>{row['strategies'][report['candidate']]['cost_usd']:.3f}</td></tr>"
        for row in report["cumulative_results"]
    )
    cumulative_effect_rows = "".join(
        f"<tr><th scope=\"row\">{row['through_position']}</th>"
        f"<td>{html.escape(effect_text(row, 'success_rate'))}</td>"
        f"<td>{html.escape(effect_text(row, 'cost_usd'))}</td></tr>"
        for row in report["cumulative_results"]
    )
    effect_rows = "".join(
        f"<tr><th scope=\"row\">{html.escape(metric.replace('_', ' '))}</th>"
        + f"<td>{effect['candidate_minus_baseline']:.3f}</td>"
        + f"<td>[{effect['lower_95']:.3f}, {effect['upper_95']:.3f}]</td>"
        + f"<td>{html.escape(effect['unit'])}</td></tr>"
        for metric, effect in report["overall"]["paired_effects"].items()
    )
    limits = "".join(
        f"<li>{html.escape(item)}</li>" for item in report["uncertainty"]["limits"]
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sequential harness benchmark · {html.escape(report['benchmark_id'])}</title>
<style>
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 1050px;
  margin: 2rem auto; padding: 0 1rem; color: #17212b; }}
table {{ border-collapse: collapse; width: 100%; margin: 1rem 0 2rem; }}
caption {{ text-align: left; font-weight: 700; margin: .5rem 0; }}
th, td {{ border: 1px solid #aab7c4; padding: .55rem; text-align: left; }}
thead th {{ background: #edf3f8; }}
.scroll {{ overflow: auto; }}
p, li {{ max-width: 78ch; }}
.note {{ border-left: 4px solid #547d69; padding: .7rem 1rem;
  background: #eff5f1; }}
</style>
</head>
<body>
<h1>Sequential harness benchmark</h1>
<p>{html.escape(report['benchmark'])} · {html.escape(report['model'])}</p>
<p class="note">{report['counts']['repository_clusters']} repository clusters ·
{report['counts']['sequences']} paired sequences ·
{report['counts']['tasks_per_sequence']} ordered tasks per sequence</p>
<h2>Overall results</h2><div class="scroll"><table><caption>Equal repository weight; cost is USD per task and duration is seconds per task</caption><thead><tr><th scope="col">Harness</th><th scope="col">Success rate (%)</th><th scope="col">Cost (USD/task)</th><th scope="col">Duration (seconds/task)</th></tr></thead><tbody>{overall_rows}</tbody></table></div>
<h2>Candidate effect: {candidate} minus {baseline}</h2><div class="scroll"><table><caption>Hierarchical paired bootstrap percentile intervals</caption><thead><tr><th scope="col">Measure</th><th scope="col">Difference</th><th scope="col">95% interval</th><th scope="col">Unit</th></tr></thead><tbody>{effect_rows}</tbody></table></div>
<h2>Position results</h2><div class="scroll"><table><caption>Results at each task position</caption><thead><tr><th scope="col">Position</th><th scope="col">Baseline pass %</th><th scope="col">Candidate pass %</th><th scope="col">Baseline cost/task</th><th scope="col">Candidate cost/task</th></tr></thead><tbody>{position_rows}</tbody></table></div>
<div class="scroll"><table><caption>Candidate effect by position: difference and 95% interval</caption><thead><tr><th scope="col">Position</th><th scope="col">Success, percentage points</th><th scope="col">Cost, USD per task</th></tr></thead><tbody>{position_effect_rows}</tbody></table></div>
<h2>Cumulative results</h2><div class="scroll"><table><caption>Mean from the first task through each position</caption><thead><tr><th scope="col">Through position</th><th scope="col">Baseline pass %</th><th scope="col">Candidate pass %</th><th scope="col">Baseline cost/task</th><th scope="col">Candidate cost/task</th></tr></thead><tbody>{cumulative_rows}</tbody></table></div>
<div class="scroll"><table><caption>Cumulative candidate effect: difference and 95% interval</caption><thead><tr><th scope="col">Through position</th><th scope="col">Success, percentage points</th><th scope="col">Cost, USD per task</th></tr></thead><tbody>{cumulative_effect_rows}</tbody></table></div>
<h2>Guardrails</h2>
<p>Success non-inferiority:
{html.escape(report['guardrails']['success_non_inferiority']['status'])};
allowed loss
{report['guardrails']['success_non_inferiority']['allowed_loss_pp']:.2f}
percentage points. Cost direction:
{html.escape(report['guardrails']['cost_direction']['status'])}.</p>
<p>Bootstrap draws: {report['uncertainty']['draws']};
seed: {report['uncertainty']['seed']}.</p>
<h2>Limits</h2><ul>{limits}</ul>
</body>
</html>"""
