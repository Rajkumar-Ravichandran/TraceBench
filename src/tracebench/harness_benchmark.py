"""Analyze repeated, paired harness benchmark results without model calls."""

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
_PASS_CUBED_TRIALS = 3


def _pass_cubed_task(task: dict[str, Any], harness: str) -> bool:
    trials = task["trials"][:_PASS_CUBED_TRIALS]
    return all(trial[harness]["success"] for trial in trials)


def _pass_cubed_block(
    benchmark: dict[str, Any], *, bootstrap_draws: int, seed: int
) -> dict[str, Any]:
    tasks = benchmark["tasks"]
    if not tasks:
        return {"enabled": False, "reason": "no tasks"}
    if any(len(task["trials"]) < _PASS_CUBED_TRIALS for task in tasks):
        return {
            "enabled": False,
            "reason": f"requires at least {_PASS_CUBED_TRIALS} paired trials per task",
        }
    baseline = benchmark["baseline"]
    candidate = benchmark["candidate"]
    per_task = []
    baseline_pass = 0
    candidate_pass = 0
    for task in tasks:
        base_ok = _pass_cubed_task(task, baseline)
        cand_ok = _pass_cubed_task(task, candidate)
        baseline_pass += int(base_ok)
        candidate_pass += int(cand_ok)
        per_task.append({
            "id": task["id"],
            baseline: base_ok,
            candidate: cand_ok,
        })
    total = len(tasks)
    rates = {
        baseline: 100.0 * baseline_pass / total,
        candidate: 100.0 * candidate_pass / total,
    }
    rng = random.Random(seed ^ 0xC1A0B3)
    rate_samples = {baseline: [], candidate: []}
    difference_samples: list[float] = []
    for _ in range(bootstrap_draws):
        selected = [rng.choice(per_task) for _ in per_task]
        baseline_rate = 100.0 * sum(row[baseline] for row in selected) / total
        candidate_rate = 100.0 * sum(row[candidate] for row in selected) / total
        rate_samples[baseline].append(baseline_rate)
        rate_samples[candidate].append(candidate_rate)
        difference_samples.append(candidate_rate - baseline_rate)

    rate_intervals = {}
    for name, values in rate_samples.items():
        ordered = sorted(values)
        rate_intervals[name] = {
            "lower_95": round(_percentile(ordered, 0.025), 6),
            "upper_95": round(_percentile(ordered, 0.975), 6),
            "unit": "percentage_points",
        }
    ordered_differences = sorted(difference_samples)
    difference_interval = {
        "estimate": round(rates[candidate] - rates[baseline], 6),
        "lower_95": round(_percentile(ordered_differences, 0.025), 6),
        "upper_95": round(_percentile(ordered_differences, 0.975), 6),
        "unit": "percentage_points",
    }

    return {
        "enabled": True,
        "method": (
            "claw-eval Pass^3: task credit only when the first "
            f"{_PASS_CUBED_TRIALS} paired trials all succeed"
        ),
        "trials_per_task": _PASS_CUBED_TRIALS,
        "tasks": per_task,
        "rates": {
            baseline: round(rates[baseline], 6),
            candidate: round(rates[candidate], 6),
        },
        "uncertainty": {
            "method": "paired task bootstrap percentile interval; resample task outcomes with replacement",
            "draws": bootstrap_draws,
            "seed": seed,
            "rates": rate_intervals,
            "candidate_minus_baseline": difference_interval,
            "limits": [
                "The bootstrap resamples tasks, not the three recorded trials within each task.",
                "Intervals can be unstable when the benchmark has few tasks.",
            ],
        },
    }


def load_harness_benchmark(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        if source.stat().st_size > _MAX_INPUT_BYTES:
            raise InputError(
                f"harness benchmark exceeds the {_MAX_INPUT_BYTES}-byte input limit"
            )
        text = source.read_text(encoding="utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except JSONNestingError as exc:
        raise InputError(f"harness benchmark contains {exc}") from exc
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        RecursionError,
    ) as exc:
        raise InputError(f"cannot read harness benchmark {source}: {exc}") from exc
    _validate(value)
    return value


def validate_harness_benchmark(value: dict[str, Any]) -> dict[str, Any]:
    """Validate an in-memory harness benchmark document."""
    _validate(value)
    return value


def _text(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _finite_non_negative(value: Any, label: str) -> None:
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
        raise InputError("harness benchmark must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("harness benchmark schema_version must be 1")
    for key in ("id", "benchmark", "model", "baseline", "candidate"):
        if not _text(value.get(key)):
            raise InputError(f"harness benchmark {key} must be a non-empty string")
    if value["baseline"] == value["candidate"]:
        raise InputError("baseline and candidate must have different names")
    tasks = value.get("tasks")
    if not isinstance(tasks, list) or len(tasks) < 2:
        raise InputError("harness benchmark must contain at least two tasks")
    task_ids: set[str] = set()
    for task_index, task in enumerate(tasks, start=1):
        where = f"harness benchmark task {task_index}"
        if not isinstance(task, dict) or not _text(task.get("id")):
            raise InputError(f"{where} needs a non-empty id")
        if task["id"] in task_ids:
            raise InputError(f"duplicate harness benchmark task id {task['id']!r}")
        task_ids.add(task["id"])
        trials = task.get("trials")
        if not isinstance(trials, list) or len(trials) < 2:
            raise InputError(f"{where} must contain at least two paired trials")
        trial_ids: set[str] = set()
        for trial_index, trial in enumerate(trials, start=1):
            trial_where = f"{where} trial {trial_index}"
            if not isinstance(trial, dict) or not _text(trial.get("replicate_id")):
                raise InputError(f"{trial_where} needs a non-empty replicate_id")
            if trial["replicate_id"] in trial_ids:
                raise InputError(
                    f"{where} has duplicate replicate_id {trial['replicate_id']!r}"
                )
            trial_ids.add(trial["replicate_id"])
            for harness in (value["baseline"], value["candidate"]):
                result = trial.get(harness)
                if not isinstance(result, dict):
                    raise InputError(f"{trial_where} needs results for {harness!r}")
                if type(result.get("success")) is not bool:
                    raise InputError(
                        f"{trial_where} {harness!r} success must be a boolean"
                    )
                _finite_non_negative(
                    result.get("cost_usd"), f"{trial_where} {harness!r} cost_usd"
                )
                _finite_non_negative(
                    result.get("duration_seconds"),
                    f"{trial_where} {harness!r} duration_seconds",
                )


def _percentile(sorted_values: list[float], fraction: float) -> float:
    position = (len(sorted_values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def _value(result: dict[str, Any], measure: str) -> float:
    if measure == "success_rate":
        return 100.0 if result["success"] else 0.0
    return float(
        result["cost_usd"] if measure == "cost_usd" else result["duration_seconds"]
    )


def evaluate_harness_benchmark(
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
    baseline_name = benchmark["baseline"]
    candidate_name = benchmark["candidate"]
    tasks = benchmark["tasks"]

    task_values: dict[str, dict[str, dict[str, list[float]]]] = {}
    for task in tasks:
        task_values[task["id"]] = {
            harness: {measure: [] for measure in _MEASURES}
            for harness in (baseline_name, candidate_name)
        }
        for trial in task["trials"]:
            for harness in (baseline_name, candidate_name):
                for measure in _MEASURES:
                    task_values[task["id"]][harness][measure].append(
                        _value(trial[harness], measure)
                    )

    strategy_summary: dict[str, dict[str, float]] = {}
    for harness in (baseline_name, candidate_name):
        strategy_summary[harness] = {
            measure: sum(
                sum(task_values[task["id"]][harness][measure])
                / len(task_values[task["id"]][harness][measure])
                for task in tasks
            )
            / len(tasks)
            for measure in _MEASURES
        }

    rng = random.Random(seed)
    bootstrap: dict[str, list[float]] = {measure: [] for measure in _MEASURES}
    for _ in range(bootstrap_draws):
        sampled_tasks = [rng.choice(tasks) for _ in tasks]
        draw = {measure: [] for measure in _MEASURES}
        for task in sampled_tasks:
            task_id = task["id"]
            baseline_trials = task_values[task_id][baseline_name]
            candidate_trials = task_values[task_id][candidate_name]
            trial_count = len(task["trials"])
            indices = [rng.randrange(trial_count) for _ in range(trial_count)]
            for measure in _MEASURES:
                baseline_mean = (
                    sum(baseline_trials[measure][i] for i in indices) / trial_count
                )
                candidate_mean = (
                    sum(candidate_trials[measure][i] for i in indices) / trial_count
                )
                draw[measure].append(candidate_mean - baseline_mean)
        for measure in _MEASURES:
            bootstrap[measure].append(sum(draw[measure]) / len(draw[measure]))

    delta: dict[str, dict[str, float | str]] = {}
    for measure in _MEASURES:
        estimate = (
            strategy_summary[candidate_name][measure]
            - strategy_summary[baseline_name][measure]
        )
        ordered = sorted(bootstrap[measure])
        delta[measure] = {
            "candidate_minus_baseline": round(estimate, 6),
            "lower_95": round(_percentile(ordered, 0.025), 6),
            "upper_95": round(_percentile(ordered, 0.975), 6),
            "unit": "percentage_points"
            if measure == "success_rate"
            else ("USD" if measure == "cost_usd" else "seconds"),
        }

    task_summary = []
    for task in tasks:
        values = {}
        for harness in (baseline_name, candidate_name):
            values[harness] = {
                measure: round(
                    sum(task_values[task["id"]][harness][measure])
                    / len(task_values[task["id"]][harness][measure]),
                    6,
                )
                for measure in _MEASURES
            }
        task_summary.append(
            {
                "id": task["id"],
                "paired_trials": len(task["trials"]),
                "strategies": values,
            }
        )

    report = {
        "benchmark_id": benchmark["id"],
        "benchmark": benchmark["benchmark"],
        "model": benchmark["model"],
        "baseline": baseline_name,
        "candidate": candidate_name,
        "tasks": task_summary,
        "strategies": {
            name: {measure: round(value, 6) for measure, value in summary.items()}
            for name, summary in strategy_summary.items()
        },
        "paired_effects": delta,
        "uncertainty": {
            "method": "hierarchical paired bootstrap: resample tasks, then paired trial indices within each sampled task",
            "draws": bootstrap_draws,
            "seed": seed,
            "paired_trials": sum(len(task["trials"]) for task in tasks),
            "task_weighting": "equal weight per task; trials are averaged within task",
            "limits": [
                "Intervals describe the selected tasks and recorded paired trials.",
                "Small task sets can produce unstable intervals; review task-level results.",
                "Success, cost, and time do not measure semantic answer quality by themselves.",
                "This report does not run a model, harness, or official task verifier.",
            ],
        },
        "local_only": True,
        "pass_cubed": _pass_cubed_block(
            benchmark, bootstrap_draws=bootstrap_draws, seed=seed
        ),
    }
    return redact(report)


def render_harness_html(report: dict[str, Any]) -> str:
    baseline = html.escape(report["baseline"])
    candidate = html.escape(report["candidate"])
    names = (report["baseline"], report["candidate"])
    rows = "".join(
        '<tr><th scope="row">'
        + html.escape(name)
        + "</th>"
        + "".join(
            f"<td>{report['strategies'][name][measure]:.3f}</td>"
            for measure in _MEASURES
        )
        + "</tr>"
        for name in names
    )
    effects = "".join(
        '<tr><th scope="row">'
        + html.escape(measure.replace("_", " "))
        + "</th>"
        + f"<td>{value['candidate_minus_baseline']:.3f}</td>"
        + f"<td>[{value['lower_95']:.3f}, {value['upper_95']:.3f}]</td>"
        + f"<td>{html.escape(value['unit'])}</td></tr>"
        for measure, value in report["paired_effects"].items()
    )
    task_rows = "".join(
        '<tr><th scope="row">'
        + html.escape(task["id"])
        + "</th>"
        + "".join(
            f"<td>{task['strategies'][name]['success_rate']:.1f}%</td>"
            f"<td>${task['strategies'][name]['cost_usd']:.3f}</td>"
            f"<td>{task['strategies'][name]['duration_seconds']:.1f}</td>"
            for name in names
        )
        + "</tr>"
        for task in report["tasks"]
    )
    limits = "".join(
        f"<li>{html.escape(item)}</li>" for item in report["uncertainty"]["limits"]
    )
    pass_cubed = report["pass_cubed"]
    pass_cubed_section = ""
    if pass_cubed["enabled"]:
        pass_intervals = pass_cubed["uncertainty"]["rates"]
        pass_rows = "".join(
            '<tr><th scope="row">'
            + html.escape(name)
            + f"</th><td>{pass_cubed['rates'][name]:.3f}%</td>"
            + f"<td>[{pass_intervals[name]['lower_95']:.3f}%, {pass_intervals[name]['upper_95']:.3f}%]</td></tr>"
            for name in names
        )
        effect = pass_cubed["uncertainty"]["candidate_minus_baseline"]
        pass_rows += (
            '<tr><th scope="row">Candidate minus baseline</th>'
            + f"<td>{effect['estimate']:+.3f} percentage points</td>"
            + f"<td>[{effect['lower_95']:+.3f}, {effect['upper_95']:+.3f}] percentage points</td></tr>"
        )
        pass_cubed_section = (
            "<h2>Pass³ robustness</h2>"
            "<p>A task passes only when the first three paired trials succeed. "
            "Intervals resample tasks; they do not resample trials.</p>"
            '<div class="scroll"><table><caption>Pass³ task rate and 95% paired task-bootstrap percentile interval</caption>'
            '<thead><tr><th scope="col">Harness</th><th scope="col">Pass³ rate</th>'
            '<th scope="col">95% interval</th></tr></thead><tbody>'
            + pass_rows
            + "</tbody></table></div>"
        )
    else:
        pass_cubed_section = (
            "<h2>Pass³ robustness</h2><p>Not available: "
            + html.escape(pass_cubed["reason"])
            + "</p>"
        )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Harness benchmark · {html.escape(report["benchmark_id"])}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#17212b}}table{{border-collapse:collapse;width:100%;margin:1rem 0 2rem}}caption{{text-align:left;font-weight:700;margin:.5rem 0}}th,td{{border:1px solid #aab7c4;padding:.55rem;text-align:left}}thead th{{background:#edf3f8}}.scroll{{overflow:auto}}p,li{{max-width:78ch}}</style>
<h1>Paired harness benchmark</h1><p>{html.escape(report["benchmark"])} · {html.escape(report["model"])}</p>
<h2>Overall results</h2><div class="scroll"><table><caption>Equal task weight; success is percent, cost is USD, and duration is seconds</caption><thead><tr><th scope="col">Harness</th><th scope="col">Success rate (%)</th><th scope="col">Mean cost (USD)</th><th scope="col">Mean duration (seconds)</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>Candidate effect: {candidate} minus {baseline}</h2><div class="scroll"><table><caption>Hierarchical paired bootstrap percentile intervals</caption><thead><tr><th scope="col">Measure</th><th scope="col">Difference</th><th scope="col">95% interval</th><th scope="col">Unit</th></tr></thead><tbody>{effects}</tbody></table></div>
{pass_cubed_section}
<h2>Task-level results</h2><div class="scroll"><table><caption>Per-task means by harness</caption><thead><tr><th scope="col" rowspan="2">Task</th><th scope="colgroup" colspan="3">{baseline}</th><th scope="colgroup" colspan="3">{candidate}</th></tr><tr><th scope="col">Pass %</th><th scope="col">Cost</th><th scope="col">Seconds</th><th scope="col">Pass %</th><th scope="col">Cost</th><th scope="col">Seconds</th></tr></thead><tbody>{task_rows}</tbody></table></div>
<p>Bootstrap draws: {report["uncertainty"]["draws"]}; seed: {report["uncertainty"]["seed"]}.</p><h2>Limits</h2><ul>{limits}</ul>
</html>"""
