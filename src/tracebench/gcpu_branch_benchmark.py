"""Measure selected-branch quality and resource trade-offs in GCPU results."""

from __future__ import annotations

import html
import json
import math
import random
import statistics
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)

MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_TASKS = 10_000
MAX_BRANCHES = 64
MAX_BOOTSTRAP_CELLS = 20_000_000


def _integer(value: Any, field: str, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise InputError(f"{field} must be an integer of at least {minimum}")
    return value


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InputError(f"{field} must be a finite non-negative number")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise InputError(f"{field} must be a finite non-negative number") from exc
    if not math.isfinite(number) or number < 0:
        raise InputError(f"{field} must be a finite non-negative number")
    return number


def _boolean(value: Any, field: str) -> bool:
    if type(value) is not bool:
        raise InputError(f"{field} must be a boolean")
    return value


def _load(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        if source.is_symlink() or not source.is_file():
            raise InputError("GCPU result input must be a regular file, not a symlink")
        with source.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(f"GCPU result exceeds the {MAX_INPUT_BYTES}-byte input limit")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except JSONNestingError as exc:
        raise InputError(f"GCPU result contains {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError, RecursionError) as exc:
        raise InputError(f"cannot read GCPU result {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError("GCPU result must be a JSON object")
    return value


def load_gcpu_branch_results(path: str | Path) -> dict[str, Any]:
    """Load the visible-mode GCPU k-way branch result format."""
    value = _load(path)
    summary = value.get("summary")
    tasks = value.get("tasks")
    if not isinstance(summary, dict) or not isinstance(tasks, dict):
        raise InputError("GCPU result needs summary and tasks objects")
    if summary.get("verify_mode") != "visible":
        raise InputError(
            "only GCPU visible verification results are supported; oracle mode is an upper bound"
        )
    k = _integer(summary.get("k"), "summary.k", minimum=2)
    if k > MAX_BRANCHES:
        raise InputError(f"summary.k must not exceed {MAX_BRANCHES}")
    task_count = _integer(summary.get("tasks"), "summary.tasks", minimum=2)
    summary_passed = _integer(summary.get("passed"), "summary.passed")
    if task_count > MAX_TASKS or len(tasks) != task_count:
        raise InputError("summary.tasks must match the number of task results and be within the limit")
    if not 0 <= summary_passed <= task_count:
        raise InputError("summary.passed must not exceed summary.tasks")

    seen_ids: set[str] = set()
    selected_passes = 0
    total_cancelled = 0
    normalized: list[dict[str, Any]] = []
    for key, task in tasks.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(task, dict):
            raise InputError("each GCPU task needs a non-empty ID and object value")
        task_id = task.get("task")
        if not isinstance(task_id, str) or not task_id.strip() or task_id != key:
            raise InputError(f"GCPU task key {key!r} must match its task field")
        if task_id in seen_ids:
            raise InputError(f"duplicate GCPU task ID {task_id!r}")
        seen_ids.add(task_id)
        if task.get("verify_mode") != "visible" or _integer(task.get("k"), f"task {key}.k", minimum=2) != k:
            raise InputError(f"GCPU task {key!r} must use visible mode and summary.k")
        greedy_passed = _boolean(task.get("greedy_passed"), f"task {key}.greedy_passed")
        selected_passed = _boolean(task.get("kway_passed"), f"task {key}.kway_passed")
        oracle_passed = _boolean(task.get("oracle_pass_at_k"), f"task {key}.oracle_pass_at_k")
        winner = _integer(task.get("winner_branch"), f"task {key}.winner_branch")
        if winner >= k:
            raise InputError(f"task {key!r}.winner_branch must be less than k")
        cancelled = _integer(task.get("cancelled_branches"), f"task {key}.cancelled_branches")
        if cancelled > k:
            raise InputError(f"task {key!r}.cancelled_branches must not exceed k")
        elapsed = _number(task.get("wall_s"), f"task {key}.wall_s")
        pass_elapsed_value = task.get("pass_wall_s")
        pass_elapsed = (
            None if pass_elapsed_value is None
            else _number(pass_elapsed_value, f"task {key}.pass_wall_s")
        )
        if pass_elapsed is not None and pass_elapsed > elapsed:
            raise InputError(f"task {key!r}.pass_wall_s must not exceed wall_s")
        gpu_calls = _integer(task.get("gpu_calls"), f"task {key}.gpu_calls")
        total_calls = _integer(task.get("total_calls"), f"task {key}.total_calls")
        if gpu_calls > total_calls:
            raise InputError(f"task {key!r}.gpu_calls must not exceed total_calls")
        branches = task.get("branches")
        if not isinstance(branches, dict) or set(branches) != {str(index) for index in range(k)}:
            raise InputError(f"task {key!r}.branches must contain exactly k indexed branches")
        branch_calls = 0
        branch_gpu_calls = 0
        branch_cancellations = 0
        for branch_id in range(k):
            branch_key = str(branch_id)
            branch = branches[branch_key]
            if not isinstance(branch, dict) or not isinstance(branch.get("stats"), dict):
                raise InputError(f"task {key!r}.branches[{branch_key!r}] needs a stats object")
            branch_calls += _integer(
                branch["stats"].get("calls"), f"task {key}.branches[{branch_key}].stats.calls"
            )
            branch_gpu_calls += _integer(
                branch["stats"].get("gpu"), f"task {key}.branches[{branch_key}].stats.gpu"
            )
            _number(branch.get("wall_s"), f"task {key}.branches[{branch_key}].wall_s")
            _boolean(branch.get("cancelled"), f"task {key}.branches[{branch_key}].cancelled")
            branch_cancellations += branch["cancelled"]
            _boolean(branch.get("hidden_passed"), f"task {key}.branches[{branch_key}].hidden_passed")
            visible = branch.get("visible_passed")
            if visible is not None:
                _boolean(visible, f"task {key}.branches[{branch_key}].visible_passed")
        if branch_calls != total_calls or branch_gpu_calls != gpu_calls:
            raise InputError(f"task {key!r} branch call totals do not match task totals")
        if branch_cancellations != cancelled:
            raise InputError(f"task {key!r}.cancelled_branches does not match branch records")
        if branches["0"]["hidden_passed"] != greedy_passed:
            raise InputError(f"task {key!r}.greedy_passed does not match branch 0")
        if branches[str(winner)]["hidden_passed"] != selected_passed:
            raise InputError(f"task {key!r}.kway_passed does not match winner_branch")
        if any(branch["hidden_passed"] for branch in branches.values()) != oracle_passed:
            raise InputError(f"task {key!r}.oracle_pass_at_k does not match branch outcomes")
        greedy_calls = _integer(
            branches["0"]["stats"].get("calls"), f"task {key}.branches[0].stats.calls"
        )
        greedy_wall = _number(branches["0"].get("wall_s"), f"task {key}.branches[0].wall_s")
        selected_passes += selected_passed
        total_cancelled += cancelled
        normalized.append({
            "id": task_id,
            "greedy_passed": greedy_passed,
            "selected_passed": selected_passed,
            "oracle_pass_at_k": oracle_passed,
            "winner_branch": winner,
            "cancelled_branches": cancelled,
            "wall_s": elapsed,
            "pass_wall_s": pass_elapsed,
            "greedy_wall_s": greedy_wall,
            "greedy_calls": greedy_calls,
            "total_calls": total_calls,
            "gpu_calls": gpu_calls,
        })

    if selected_passes != summary_passed:
        raise InputError("summary.passed does not match task kway_passed values")
    summary_cancelled = summary.get("branches_cancelled")
    if summary_cancelled is not None and _integer(summary_cancelled, "summary.branches_cancelled") != total_cancelled:
        raise InputError("summary.branches_cancelled does not match task cancellation counts")
    return {"k": k, "tasks": normalized}


def _wilson(successes: int, trials: int) -> list[float]:
    z = 1.959963984540054
    rate = successes / trials
    denominator = 1 + z * z / trials
    center = (rate + z * z / (2 * trials)) / denominator
    radius = z * math.sqrt(rate * (1 - rate) / trials + z * z / (4 * trials * trials)) / denominator
    return [
        round((center - radius) * 100, 3), round((center + radius) * 100, 3)
    ]


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _validate_normalized(data: Any) -> None:
    if not isinstance(data, dict):
        raise InputError("normalized GCPU result must be an object")
    k = _integer(data.get("k"), "normalized k", minimum=2)
    if k > MAX_BRANCHES:
        raise InputError(f"normalized k must not exceed {MAX_BRANCHES}")
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not 2 <= len(tasks) <= MAX_TASKS:
        raise InputError(f"normalized tasks must contain 2 to {MAX_TASKS} entries")
    ids: set[str] = set()
    for index, task in enumerate(tasks, 1):
        where = f"normalized task {index}"
        if not isinstance(task, dict) or not isinstance(task.get("id"), str) or not task["id"].strip():
            raise InputError(f"{where} needs a non-empty id")
        if task["id"] in ids:
            raise InputError(f"duplicate normalized task ID {task['id']!r}")
        ids.add(task["id"])
        for key in ("greedy_passed", "selected_passed", "oracle_pass_at_k"):
            _boolean(task.get(key), f"{where}.{key}")
        if _integer(task.get("winner_branch"), f"{where}.winner_branch") >= k:
            raise InputError(f"{where}.winner_branch must be less than k")
        if _integer(task.get("cancelled_branches"), f"{where}.cancelled_branches") > k:
            raise InputError(f"{where}.cancelled_branches must not exceed k")
        for key in ("wall_s", "greedy_wall_s"):
            _number(task.get(key), f"{where}.{key}")
        if task.get("pass_wall_s") is not None:
            _number(task["pass_wall_s"], f"{where}.pass_wall_s")
        greedy_calls = _integer(task.get("greedy_calls"), f"{where}.greedy_calls")
        total_calls = _integer(task.get("total_calls"), f"{where}.total_calls")
        if greedy_calls > total_calls:
            raise InputError(f"{where}.total_calls must include greedy branch calls")
        if _integer(task.get("gpu_calls"), f"{where}.gpu_calls") > total_calls:
            raise InputError(f"{where}.gpu_calls must not exceed total_calls")


def evaluate_gcpu_branch_results(
    data: dict[str, Any], *, bootstrap_draws: int = 10_000, seed: int = 42
) -> dict[str, Any]:
    """Summarize visible branch selection, oracle upper bound, and measured overhead."""
    _validate_normalized(data)
    if isinstance(bootstrap_draws, bool) or not isinstance(bootstrap_draws, int) or bootstrap_draws < 100:
        raise InputError("bootstrap draws must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise InputError("bootstrap seed must be an integer")
    tasks = data["tasks"]
    n = len(tasks)
    if n < 2 or bootstrap_draws * n > MAX_BOOTSTRAP_CELLS:
        raise InputError(
            "task count and bootstrap draws exceed the 20,000,000 resampling-cell limit"
        )
    greedy_count = sum(task["greedy_passed"] for task in tasks)
    selected_count = sum(task["selected_passed"] for task in tasks)
    oracle_count = sum(task["oracle_pass_at_k"] for task in tasks)
    rescues = sum(not task["greedy_passed"] and task["selected_passed"] for task in tasks)
    regressions = sum(task["greedy_passed"] and not task["selected_passed"] for task in tasks)
    oracle_misses = sum(task["oracle_pass_at_k"] and not task["selected_passed"] for task in tasks)
    deltas = [100.0 * (task["selected_passed"] - task["greedy_passed"]) for task in tasks]
    rng = random.Random(seed)
    bootstrap = [sum(rng.choice(deltas) for _ in range(n)) / n for _ in range(bootstrap_draws)]
    lift = 100.0 * (selected_count - greedy_count) / n
    extra_calls = statistics.mean(task["total_calls"] - task["greedy_calls"] for task in tasks)
    extra_successes = selected_count - greedy_count
    pass_wall_times = [task["pass_wall_s"] for task in tasks if task["pass_wall_s"] is not None]
    return {
        "format": "gcpu-visible-branch-results",
        "k": data["k"],
        "task_count": n,
        "pass_rates": {
            "greedy": {"passed": greedy_count, "rate_pct": round(100 * greedy_count / n, 3), "wilson_95_pct": _wilson(greedy_count, n)},
            "selected_branch": {"passed": selected_count, "rate_pct": round(100 * selected_count / n, 3), "wilson_95_pct": _wilson(selected_count, n)},
            "oracle_pass_at_k_upper_bound": {"passed": oracle_count, "rate_pct": round(100 * oracle_count / n, 3), "wilson_95_pct": _wilson(oracle_count, n)},
        },
        "paired_effect": {
            "selected_minus_greedy_percentage_points": round(lift, 3),
            "bootstrap_95_pct": [round(_percentile(bootstrap, 0.025), 3), round(_percentile(bootstrap, 0.975), 3)],
            "method": "paired task bootstrap; one recorded result per task",
            "draws": bootstrap_draws,
            "seed": seed,
        },
        "selection": {
            "rescued_greedy_failures": rescues,
            "regressed_greedy_passes": regressions,
            "oracle_passes_missed_by_selection": oracle_misses,
        },
        "resource_summary": {
            "mean_greedy_branch_calls_per_task": round(statistics.mean(task["greedy_calls"] for task in tasks), 3),
            "mean_all_branch_calls_per_task": round(statistics.mean(task["total_calls"] for task in tasks), 3),
            "mean_extra_calls_per_task": round(extra_calls, 3),
            "extra_calls_per_net_additional_pass": round(extra_calls * n / extra_successes, 3) if extra_successes > 0 else None,
            "mean_gpu_calls_per_task": round(statistics.mean(task["gpu_calls"] for task in tasks), 3),
            "mean_cancelled_branches_per_task": round(statistics.mean(task["cancelled_branches"] for task in tasks), 3),
            "median_greedy_branch_wall_seconds": round(statistics.median(task["greedy_wall_s"] for task in tasks), 3),
            "median_branch_search_wall_seconds": round(statistics.median(task["wall_s"] for task in tasks), 3),
            "median_selected_pass_wall_seconds": round(statistics.median(pass_wall_times), 3) if pass_wall_times else None,
        },
        "task_results": [
            {
                "id": task["id"],
                "greedy_passed": task["greedy_passed"],
                "selected_passed": task["selected_passed"],
                "oracle_pass_at_k": task["oracle_pass_at_k"],
                "winner_branch": task["winner_branch"],
                "calls": {"greedy_branch": task["greedy_calls"], "all_branches": task["total_calls"]},
            }
            for task in tasks
        ],
        "limits": [
            "Oracle pass@k is an upper bound from hidden-test outcomes across branches; it is not the visible selector's result.",
            "The paired bootstrap resamples tasks only. It does not include repeated-run or model-sampling variation.",
            "Timing and call totals are descriptive. Parallel branches can contend for shared hardware.",
            "This report analyzes recorded results. It does not run GCPU, a model, or hidden tests.",
        ],
        "local_only": True,
    }


def render_gcpu_branch_html(report: dict[str, Any]) -> str:
    rates = report["pass_rates"]
    effect = report["paired_effect"]
    resources = report["resource_summary"]
    rate_rows = "".join(
        "<tr><th scope=\"row\">" + html.escape(label) + "</th>"
        + f"<td>{item['passed']} / {report['task_count']}</td><td>{item['rate_pct']:.1f}%</td>"
        + f"<td>{item['wilson_95_pct'][0]:.1f}–{item['wilson_95_pct'][1]:.1f}%</td></tr>"
        for label, item in (
            ("Greedy branch", rates["greedy"]),
            ("Visible selector", rates["selected_branch"]),
            ("Oracle pass@k upper bound", rates["oracle_pass_at_k_upper_bound"]),
        )
    )
    task_rows = "".join(
        "<tr><th scope=\"row\">" + html.escape(task["id"]) + "</th>"
        + f"<td>{'Pass' if task['greedy_passed'] else 'Fail'}</td>"
        + f"<td>{'Pass' if task['selected_passed'] else 'Fail'}</td>"
        + f"<td>{'Pass' if task['oracle_pass_at_k'] else 'Fail'}</td>"
        + f"<td>{task['calls']['greedy_branch']}</td><td>{task['calls']['all_branches']}</td></tr>"
        for task in report["task_results"]
    )
    limits = "".join(f"<li>{html.escape(item)}</li>" for item in report["limits"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GCPU branch search evaluation</title><style>
:root{{color-scheme:light;--ink:#14261f;--muted:#53645d;--line:#d8e2dc;--accent:#176b50;--wash:#f2f7f4}}
*{{box-sizing:border-box}}body{{margin:0;background:#f8faf9;color:var(--ink);font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1040px;margin:0 auto;padding:40px 24px 64px}}h1{{font-size:clamp(2rem,5vw,3.2rem);line-height:1.08;letter-spacing:-.04em;margin:8px 0 14px}}
h2{{font-size:1.2rem;margin:0 0 14px}}p{{max-width:76ch;color:var(--muted)}}.eyebrow{{color:var(--accent);font-size:.78rem;font-weight:750;letter-spacing:.12em;text-transform:uppercase}}
.hero,.panel{{background:white;border:1px solid var(--line);border-radius:18px;padding:24px;margin:20px 0}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-top:22px}}.stat{{background:var(--wash);border-radius:12px;padding:16px}}
.stat strong{{display:block;font-size:1.55rem;letter-spacing:-.03em}}.stat span{{color:var(--muted);font-size:.88rem}}
.scroll{{max-width:100%;overflow-x:auto;overscroll-behavior-x:contain;scrollbar-width:thin;scrollbar-color:var(--accent) var(--wash)}}.scroll:focus-visible{{outline:3px solid var(--accent);outline-offset:3px}}.scroll-hint{{display:none;margin:0 0 8px;font-size:.82rem;color:var(--muted)}}table{{width:100%;border-collapse:collapse;text-align:left;font-variant-numeric:tabular-nums}}table.pass-rates{{min-width:42rem}}table.resource-use{{min-width:34rem}}table.task-results{{min-width:58rem}}th,td{{padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}}thead th{{color:var(--muted);font-size:.84rem}}
.callout{{border-left:4px solid var(--accent);background:var(--wash);padding:12px 16px;border-radius:4px 10px 10px 4px}}.small{{font-size:.9rem}}footer{{margin-top:24px;color:var(--muted)}}
@media(max-width:42rem){{.scroll-hint{{display:block}}}}
</style></head><body><main><section class="hero"><div class="eyebrow">Offline benchmark · visible verification · k = {report['k']}</div>
<h1>Does branch search solve more tasks?</h1><p>Compare the recorded greedy result with the branch selected by visible tests. The oracle line shows the best result found by hidden tests across all branches. It is an upper bound, not the deployed selection result.</p>
<div class="stats"><div class="stat"><strong>{effect['selected_minus_greedy_percentage_points']:+.1f} pp</strong><span>selected minus greedy pass rate</span></div>
<div class="stat"><strong>{effect['bootstrap_95_pct'][0]:+.1f} to {effect['bootstrap_95_pct'][1]:+.1f} pp</strong><span>paired task bootstrap 95% interval</span></div>
<div class="stat"><strong>{report['selection']['rescued_greedy_failures']}</strong><span>greedy failures rescued</span></div>
<div class="stat"><strong>{report['selection']['oracle_passes_missed_by_selection']}</strong><span>oracle successes missed by selector</span></div></div></section>
<section class="panel"><h2>Pass rates</h2><p class="scroll-hint">Focus the table and press left or right arrow to view all columns.</p><div class="scroll" role="region" aria-label="Pass rates table. Use left and right arrow keys to scroll." tabindex="0"><table class="pass-rates"><thead><tr><th scope="col">Strategy</th><th scope="col">Tasks passed</th><th scope="col">Rate</th><th scope="col">Wilson 95% interval</th></tr></thead><tbody>{rate_rows}</tbody></table></div>
<p class="small">Rates use {report['task_count']} paired tasks. The interval for the difference resamples tasks with seed {effect['seed']} across {effect['draws']:,} draws.</p></section>
<section class="panel"><h2>Resource use</h2><p class="scroll-hint">Focus the table and press left or right arrow to view all values.</p><div class="scroll" role="region" aria-label="Resource use table. Use left and right arrow keys to scroll." tabindex="0"><table class="resource-use"><tbody>
<tr><th scope="row">Mean calls in greedy branch</th><td>{resources['mean_greedy_branch_calls_per_task']:.1f} per task</td></tr>
<tr><th scope="row">Mean calls across all branches</th><td>{resources['mean_all_branch_calls_per_task']:.1f} per task</td></tr>
<tr><th scope="row">Mean cancelled branches</th><td>{resources['mean_cancelled_branches_per_task']:.2f} per task</td></tr>
<tr><th scope="row">Median greedy branch wall time</th><td>{resources['median_greedy_branch_wall_seconds']:.1f} seconds</td></tr>
<tr><th scope="row">Median branch-search wall time</th><td>{resources['median_branch_search_wall_seconds']:.1f} seconds</td></tr>
</tbody></table></div><p class="small">Call and timing totals are descriptive. Parallel branches can contend for shared GPU capacity.</p></section>
<section class="panel"><h2>Task-level results</h2><p class="scroll-hint">Focus the table and press left or right arrow to view all columns.</p><div class="scroll" role="region" aria-label="Task-level results table. Use left and right arrow keys to scroll." tabindex="0"><table class="task-results"><thead><tr><th scope="col">Task</th><th scope="col">Greedy</th><th scope="col">Selected</th><th scope="col">Oracle upper bound</th><th scope="col">Greedy calls</th><th scope="col">All branch calls</th></tr></thead><tbody>{task_rows}</tbody></table></div></section>
<section class="panel"><h2>Limits</h2><ul>{limits}</ul><div class="callout">The evaluator reads result JSON only. It does not need GCPU, an NVIDIA GPU, model weights, or an API key.</div></section>
<footer>Generated by TraceBench. This report contains task IDs and aggregate measurements, but no prompts or tool output.</footer></main><script>
document.querySelectorAll(".scroll").forEach((region) => {{
  region.addEventListener("keydown", (event) => {{
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {{
      event.preventDefault();
      region.scrollLeft += event.key === "ArrowRight" ? 80 : -80;
    }} else if (event.key === "Home" || event.key === "End") {{
      event.preventDefault();
      region.scrollLeft = event.key === "End" ? region.scrollWidth : 0;
    }}
  }});
}});
</script></body></html>"""
