"""Analyze local Context Mode benchmark exports without exposing case text."""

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

MAX_INPUT_BYTES = 20 * 1024 * 1024
MAX_CASES = 20_000
MAX_BOOTSTRAP_RESAMPLE_OPERATIONS = 10_000_000


def _number(value: Any, field: str, *, minimum: float = 0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{field} must be a finite number")
    number = float(value)
    if not math.isfinite(number) or number < minimum:
        raise InputError(f"{field} must be a finite number of at least {minimum:g}")
    return number


def _metric(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError(f"{field} must be an object")
    count = value.get("n")
    if type(count) is not int or count < 1:
        raise InputError(f"{field}.n must be a positive integer")
    median = _number(value.get("median"), f"{field}.median")
    minimum = _number(value.get("min"), f"{field}.min")
    maximum = _number(value.get("max"), f"{field}.max")
    sigma = _number(value.get("sigma", 0), f"{field}.sigma")
    if not minimum <= median <= maximum:
        raise InputError(f"{field} must satisfy min <= median <= max")
    samples = value.get("samples")
    parsed_samples = None
    if samples is not None:
        if not isinstance(samples, list) or len(samples) != count:
            raise InputError(f"{field}.samples must contain exactly n measurements")
        parsed_samples = [
            _number(sample, f"{field}.samples[{index}]")
            for index, sample in enumerate(samples, 1)
        ]
    return {
        "n": count,
        "median": median,
        "min": minimum,
        "max": maximum,
        "sigma": sigma,
        "samples": parsed_samples,
    }


def _resampled_median(metric: dict[str, Any], rng: random.Random) -> float:
    samples = metric["samples"]
    if not samples:
        return metric["median"]
    return statistics.median(rng.choices(samples, k=len(samples)))


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _interval(values: list[float]) -> list[float]:
    return [_percentile(values, 0.025), _percentile(values, 0.975)]


def _fixture_signature(row: dict[str, Any], fixtures: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    names = row.get("inputs", [])
    if not isinstance(names, list) or any(not isinstance(name, str) for name in names):
        raise InputError("benchmark case inputs must be an array of fixture names")
    if len(set(names)) != len(names):
        raise InputError("benchmark case inputs must not contain duplicate fixture names")
    signature = []
    for name in names:
        fixture = fixtures.get(name)
        digest = fixture.get("sha256") if isinstance(fixture, dict) else None
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest.lower()):
            raise InputError("every benchmark input must have a valid fixture SHA-256")
        signature.append(digest.lower())
    return tuple(sorted(signature))


def _load(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(f"Context Mode benchmark exceeds {MAX_INPUT_BYTES} bytes")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        data = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except JSONNestingError as exc:
        raise InputError(f"Context Mode benchmark contains {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError, RecursionError) as exc:
        raise InputError(f"cannot read Context Mode benchmark {path}: {exc}") from exc

    if not isinstance(data, dict) or data.get("schema") != 1:
        raise InputError("Context Mode benchmark schema must be 1")
    context_mode = data.get("context_mode")
    if not isinstance(context_mode, dict):
        raise InputError("Context Mode benchmark context_mode must be an object")
    for key in ("version", "commit"):
        if not isinstance(context_mode.get(key), str) or not context_mode[key].strip():
            raise InputError(f"Context Mode benchmark context_mode.{key} must be a non-empty string")
    results = data.get("results")
    if not isinstance(results, list) or not results or len(results) > MAX_CASES:
        raise InputError(f"Context Mode benchmark results must contain 1 to {MAX_CASES} cases")
    fixtures = data.get("fixtures")
    if not isinstance(fixtures, dict):
        raise InputError("Context Mode benchmark fixtures must be an object")
    quality_misses = data.get("quality_misses", [])
    if not isinstance(quality_misses, list):
        raise InputError("Context Mode benchmark quality_misses must be an array")

    cases = []
    seen_ids = set()
    for index, row in enumerate(results, 1):
        label = f"benchmark case {index}"
        if not isinstance(row, dict):
            raise InputError(f"{label} must be an object")
        case_id = row.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError(f"{label} id must be a non-empty string")
        if case_id in seen_ids:
            raise InputError("Context Mode benchmark contains duplicate case IDs")
        seen_ids.add(case_id)
        if type(row.get("ok")) is not bool or type(row.get("synthetic")) is not bool:
            raise InputError(f"{label} ok and synthetic fields must be booleans")
        metrics = row.get("metrics")
        if not isinstance(metrics, dict) or not metrics:
            raise InputError(f"{label} metrics must be a non-empty object")
        selected_metrics = {
            key: _metric(value, f"{label}.{key}")
            for key, value in metrics.items()
            if isinstance(key, str)
        }
        if len(selected_metrics) != len(metrics):
            raise InputError(f"{label} metric names must be strings")
        if "raw_bytes" in selected_metrics and "ctx_bytes" in selected_metrics and selected_metrics["raw_bytes"]["n"] != selected_metrics["ctx_bytes"]["n"]:
            raise InputError(f"{label} raw_bytes and ctx_bytes must use the same run count")
        cases.append({
            "id": case_id,
            "group": row.get("group") if isinstance(row.get("group"), str) else "unknown",
            "synthetic": row["synthetic"],
            "ok": row["ok"],
            "signature": _fixture_signature(row, fixtures),
            "metrics": selected_metrics,
        })

    env = data.get("env", {})
    if not isinstance(env, dict):
        raise InputError("Context Mode benchmark env must be an object")
    for key in ("platform", "arch", "node", "os", "cpu"):
        if env.get(key) is not None and not isinstance(env[key], str):
            raise InputError(f"Context Mode benchmark env.{key} must be a string")
    cores = env.get("cores")
    if cores is not None and (type(cores) is not int or cores < 1):
        raise InputError("Context Mode benchmark env.cores must be a positive integer")
    cpu = env.get("cpu")
    ram_gb = env.get("ram_gb")
    if ram_gb is not None:
        ram_gb = _number(ram_gb, "Context Mode benchmark env.ram_gb", minimum=0.01)
    return {
        "date": data.get("date") if isinstance(data.get("date"), str) else None,
        "runs": data.get("runs") if type(data.get("runs")) is int and data["runs"] > 0 else None,
        "context_mode": {"version": context_mode["version"], "commit": context_mode["commit"]},
        "environment": {key: env.get(key) for key in ("platform", "arch", "node")},
        "timing_environment": {"os": env.get("os"), "cpu": cpu, "cores": cores, "ram_gb": ram_gb},
        "quality_miss_count": len(quality_misses),
        "cases": cases,
    }


def _summarize(cases: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [case for case in cases if case["ok"]]
    byte_cases = [case for case in usable if "raw_bytes" in case["metrics"] and "ctx_bytes" in case["metrics"]]
    savings = [
        (case["metrics"]["raw_bytes"]["median"] - case["metrics"]["ctx_bytes"]["median"])
        / case["metrics"]["raw_bytes"]["median"]
        for case in byte_cases
        if case["metrics"]["raw_bytes"]["median"] > 0
    ]
    grouped: dict[str, dict[str, list[float]]] = {}
    cases_by_group: dict[str, list[dict[str, Any]]] = {}
    for case in usable:
        group = case["group"]
        cases_by_group.setdefault(group, []).append(case)
        grouped.setdefault(group, {})
        for metric_name, metric in case["metrics"].items():
            grouped[group].setdefault(metric_name, []).append(metric["median"])
    group_refs = {name: f"group-{index:03d}" for index, name in enumerate(sorted(grouped), 1)}
    metric_summary = [
        {
            "group": group_refs[group],
            "metric": metric_name,
            "case_count": len(values),
            "median_of_case_medians": statistics.median(values),
            "minimum_case_median": min(values),
            "maximum_case_median": max(values),
        }
        for group, metrics in sorted(grouped.items())
        for metric_name, values in sorted(metrics.items())
    ]
    group_summary = []
    for group, group_cases in sorted(cases_by_group.items()):
        group_byte_cases = [
            case for case in group_cases
            if "raw_bytes" in case["metrics"] and "ctx_bytes" in case["metrics"]
        ]
        group_raw = sum(case["metrics"]["raw_bytes"]["median"] for case in group_byte_cases)
        group_context = sum(case["metrics"]["ctx_bytes"]["median"] for case in group_byte_cases)
        group_savings = [
            (case["metrics"]["raw_bytes"]["median"] - case["metrics"]["ctx_bytes"]["median"])
            / case["metrics"]["raw_bytes"]["median"]
            for case in group_byte_cases if case["metrics"]["raw_bytes"]["median"] > 0
        ]
        group_summary.append({
            "group": group_refs[group],
            "successful_case_count": len(group_cases),
            "byte_comparison_case_count": len(group_byte_cases),
            "raw_bytes_sum_of_case_medians": group_raw,
            "context_bytes_sum_of_case_medians": group_context,
            "byte_saving_weighted_by_raw_bytes": (group_raw - group_context) / group_raw if group_raw else None,
            "median_case_byte_saving": statistics.median(group_savings) if group_savings else None,
            "negative_saving_case_count": sum(value < 0 for value in group_savings),
        })
    return {
        "case_count": len(cases),
        "successful_case_count": len(usable),
        "failed_case_count": len(cases) - len(usable),
        "negative_saving_case_count": sum(value < 0 for value in savings),
        "byte_comparison_case_count": len(byte_cases),
        "byte_saving_by_group": group_summary,
        "metric_summary_by_group": metric_summary,
    }


def _bootstrap_comparison(
    paired: list[tuple[dict[str, Any], dict[str, Any]]],
    byte_pairs: list[tuple[dict[str, Any], dict[str, Any]]],
    *,
    timing_compatible: bool,
    group_refs: dict[str, str],
    draws: int,
    seed: int,
) -> dict[str, Any]:
    rng = random.Random(seed)
    metric_pairs: dict[tuple[str, str], list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for first, second in paired:
        if first["group"] != second["group"]:
            continue
        for metric_name in sorted(first["metrics"].keys() & second["metrics"].keys()):
            if metric_name.endswith("_ms") and not timing_compatible:
                continue
            metric_pairs.setdefault((first["group"], metric_name), []).append((first, second))

    metric_draws = {key: [] for key in metric_pairs}
    byte_draws: dict[str, dict[str, list[float]]] = {}
    byte_groups = sorted({first["group"] for first, _ in byte_pairs})
    for group in byte_groups:
        byte_draws[group] = {"delta": [], "relative": []}

    resamples_per_iteration = 0
    for (_, metric_name), rows in metric_pairs.items():
        largest_run_sample_pair = max(
            len(first["metrics"][metric_name]["samples"] or [])
            + len(second["metrics"][metric_name]["samples"] or [])
            for first, second in rows
        )
        resamples_per_iteration += len(rows) * (1 + largest_run_sample_pair)
    for group in byte_groups:
        rows = [(first, second) for first, second in byte_pairs if first["group"] == group]
        largest_byte_sample_pair = max(
            len(first["metrics"]["ctx_bytes"]["samples"] or [])
            + len(second["metrics"]["ctx_bytes"]["samples"] or [])
            for first, second in rows
        )
        resamples_per_iteration += len(rows) * (1 + largest_byte_sample_pair)
    if draws * resamples_per_iteration > MAX_BOOTSTRAP_RESAMPLE_OPERATIONS:
        raise InputError(
            "bootstrap request exceeds the resampling limit; reduce draws or compare fewer cases"
        )

    for _ in range(draws):
        for (group, metric_name), rows in metric_pairs.items():
            sampled_rows = rng.choices(rows, k=len(rows))
            deltas = [
                _resampled_median(second["metrics"][metric_name], rng)
                - _resampled_median(first["metrics"][metric_name], rng)
                for first, second in sampled_rows
            ]
            metric_draws[(group, metric_name)].append(statistics.median(deltas))

        for group in byte_groups:
            rows = [(first, second) for first, second in byte_pairs if first["group"] == group]
            sampled_rows = rng.choices(rows, k=len(rows))
            baseline_total = sum(
                _resampled_median(first["metrics"]["ctx_bytes"], rng)
                for first, _ in sampled_rows
            )
            candidate_total = sum(
                _resampled_median(second["metrics"]["ctx_bytes"], rng)
                for _, second in sampled_rows
            )
            change = candidate_total - baseline_total
            byte_draws[group]["delta"].append(change)
            if baseline_total > 0:
                byte_draws[group]["relative"].append(change / baseline_total)

    return {
        "method": (
            "Hierarchical percentile bootstrap: resample matched cases within group, then "
            "resample baseline and candidate run measurements independently within each case. "
            "The exports do not identify paired runs. Metrics without raw samples hold their "
            "published case median fixed."
        ),
        "draws": draws,
        "seed": seed,
        "metric_deltas_by_group": [
            {
                "group": group_refs[group],
                "metric": metric_name,
                "case_count": len(metric_pairs[(group, metric_name)]),
                "interval_95": _interval(values),
            }
            for (group, metric_name), values in sorted(metric_draws.items())
        ],
        "context_bytes_change_by_group": [
            {
                "group": group_refs[group],
                "case_count": len([first for first, _ in byte_pairs if first["group"] == group]),
                "absolute_delta_interval_95": _interval(values["delta"]),
                "relative_change_interval_95": _interval(values["relative"]) if values["relative"] else None,
            }
            for group, values in sorted(byte_draws.items())
        ],
    }


def evaluate_context_mode_report(
    baseline_path: str | Path,
    candidate_path: str | Path | None = None,
    *,
    bootstrap_draws: int = 0,
    seed: int = 42,
) -> dict[str, Any]:
    """Summarize or compare Context Mode aggregate exports with fixture pairing."""
    if isinstance(bootstrap_draws, bool) or not isinstance(bootstrap_draws, int) or bootstrap_draws < 0:
        raise InputError("bootstrap draws must be a non-negative integer")
    if bootstrap_draws and bootstrap_draws < 100:
        raise InputError("bootstrap draws must be at least 100 when requested")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise InputError("bootstrap seed must be an integer")
    if bootstrap_draws and candidate_path is None:
        raise InputError("Context Mode bootstrap requires a baseline and candidate comparison")
    baseline = _load(Path(baseline_path))
    report: dict[str, Any] = {
        "schema_version": 1,
        "source": "Context Mode aggregate benchmark export",
        "baseline": {key: value for key, value in baseline.items() if key not in {"cases", "timing_environment"}},
        "summary": _summarize(baseline["cases"]),
        "limits": [
            "Byte and latency measurements come from the input benchmark export.",
            "This report does not assess answer quality, task success, or semantic evidence retention.",
            "Byte reductions are grouped by benchmark category and sum per-case medians within each category; they are not pooled raw measurements.",
        ],
    }
    if candidate_path is None:
        return report

    candidate = _load(Path(candidate_path))
    base_by_id = {case["id"]: case for case in baseline["cases"]}
    candidate_by_id = {case["id"]: case for case in candidate["cases"]}
    shared_ids = sorted(base_by_id.keys() & candidate_by_id.keys())
    paired = [
        (base_by_id[case_id], candidate_by_id[case_id])
        for case_id in shared_ids
        if base_by_id[case_id]["signature"] == candidate_by_id[case_id]["signature"]
        and base_by_id[case_id]["synthetic"] == candidate_by_id[case_id]["synthetic"]
        and base_by_id[case_id]["group"] == candidate_by_id[case_id]["group"]
        and base_by_id[case_id]["ok"] and candidate_by_id[case_id]["ok"]
    ]
    base_paired = [first for first, _ in paired]
    candidate_paired = [second for _, second in paired]
    timing_compatible = (
        baseline["environment"].get("platform") == candidate["environment"].get("platform")
        and baseline["environment"].get("arch") == candidate["environment"].get("arch")
        and baseline["environment"].get("node") == candidate["environment"].get("node")
        and baseline["environment"].get("os") == candidate["environment"].get("os")
        and baseline["timing_environment"].get("cpu") is not None
        and baseline["timing_environment"].get("ram_gb") is not None
        and baseline["timing_environment"] == candidate["timing_environment"]
    )
    base_summary = _summarize(base_paired)
    candidate_summary = _summarize(candidate_paired)
    byte_pairs = [
        (first, second) for first, second in paired
        if all("raw_bytes" in case["metrics"] and "ctx_bytes" in case["metrics"] for case in (first, second))
    ]
    comparison_group_refs = {
        name: f"group-{index:03d}"
        for index, name in enumerate(sorted({first["group"] for first, _ in paired}), 1)
    }
    metric_changes: dict[tuple[str, str], list[float]] = {}
    for first, second in paired:
        if first["group"] != second["group"]:
            continue
        for metric_name in first["metrics"].keys() & second["metrics"].keys():
            if metric_name.endswith("_ms") and not timing_compatible:
                continue
            key = (first["group"], metric_name)
            metric_changes.setdefault(key, []).append(
                second["metrics"][metric_name]["median"] - first["metrics"][metric_name]["median"]
            )
    byte_changes = []
    byte_groups = sorted({first["group"] for first, _ in byte_pairs})
    for group in byte_groups:
        group_pairs = [(first, second) for first, second in byte_pairs if first["group"] == group]
        base_context = sum(first["metrics"]["ctx_bytes"]["median"] for first, _ in group_pairs)
        candidate_context = sum(second["metrics"]["ctx_bytes"]["median"] for _, second in group_pairs)
        byte_changes.append({
            "group": comparison_group_refs[group],
            "case_count": len(group_pairs),
            "context_bytes_delta_candidate_minus_baseline": candidate_context - base_context,
            "context_bytes_change_pct": (candidate_context - base_context) / base_context if base_context else None,
        })
    report["candidate"] = {key: value for key, value in candidate.items() if key not in {"cases", "timing_environment"}}
    report["comparison"] = {
        "matched_cases": len(paired),
        "shared_case_ids": len(shared_ids),
        "unmatched_case_count": len(base_by_id.keys() ^ candidate_by_id.keys()),
        "incompatible_shared_case_count": len(shared_ids) - len(paired),
        "timing_comparable_environment": timing_compatible,
        "baseline_matched_summary": base_summary,
        "candidate_matched_summary": candidate_summary,
        "byte_metric_matched_cases": len(byte_pairs),
        "context_bytes_change_by_group": byte_changes,
        "metric_deltas_by_group": [
            {"group": comparison_group_refs[group], "metric": metric_name, "case_count": len(values), "median_delta": statistics.median(values)}
            for (group, metric_name), values in sorted(metric_changes.items())
        ],
    }
    if bootstrap_draws:
        report["comparison"]["bootstrap"] = _bootstrap_comparison(
            paired,
            byte_pairs,
            timing_compatible=timing_compatible,
            group_refs=comparison_group_refs,
            draws=bootstrap_draws,
            seed=seed,
        )
    return report


def render_context_mode_html(report: dict[str, Any]) -> str:
    """Render a self-contained summary that contains metrics only."""
    summary = report["summary"]
    cards = [
        ("Cases", f"{summary['successful_case_count']:,} / {summary['case_count']:,}"),
        ("Byte-comparable cases", f"{summary['byte_comparison_case_count']:,}"),
        ("Negative-saving cases", f"{summary['negative_saving_case_count']:,}"),
        ("Quality misses reported", f"{report['baseline']['quality_miss_count']:,}"),
    ]
    card_html = "".join(
        f'<article><span>{html.escape(label)}</span><strong>{html.escape(value)}</strong></article>'
        for label, value in cards
    )
    notes = "".join(f"<li>{html.escape(note)}</li>" for note in report["limits"])
    metric_rows = "".join(
        f'<tr><td>{html.escape(row["group"])}</td><td>{html.escape(row["metric"])}</td>'
        f'<td>{row["case_count"]:,}</td><td>{row["median_of_case_medians"]:,.2f}</td>'
        f'<td>{row["minimum_case_median"]:,.2f}</td><td>{row["maximum_case_median"]:,.2f}</td></tr>'
        for row in summary["metric_summary_by_group"]
    )
    def _pct_cell(value: float | None, *, signed: bool = False) -> str:
        if value is None:
            return "Not measured"
        return f"{value:+.1%}" if signed else f"{value:.1%}"

    byte_rows = "".join(
        f'<tr><td>{html.escape(row["group"])}</td><td>{row["byte_comparison_case_count"]:,}</td>'
        f'<td>{_pct_cell(row["byte_saving_weighted_by_raw_bytes"])}</td>'
        f'<td>{row["negative_saving_case_count"]:,}</td></tr>'
        for row in summary["byte_saving_by_group"]
    )
    comparison_html = ""
    bootstrap_html = ""
    if "comparison" in report:
        comparison = report["comparison"]
        changes = "".join(
            f'<tr><td>{html.escape(row["group"])}</td><td>{html.escape(row["metric"])}</td>'
            f'<td>{row["case_count"]:,}</td><td>{row["median_delta"]:+,.2f}</td></tr>'
            for row in comparison["metric_deltas_by_group"]
        )
        byte_changes = "".join(
            f'<tr><td>{html.escape(row["group"])}</td><td>{row["case_count"]:,}</td>'
            f'<td>{row["context_bytes_delta_candidate_minus_baseline"]:+,.0f}</td>'
            f'<td>{_pct_cell(row["context_bytes_change_pct"], signed=True)}</td></tr>'
            for row in comparison["context_bytes_change_by_group"]
        )
        no_metric_rows = '<tr><td colspan="4">No compatible metric pairs</td></tr>'
        no_byte_rows = '<tr><td colspan="4">No compatible byte pairs</td></tr>'
        comparison_html = (
            "<section><h2>Matched comparison</h2>"
            f"<p>{comparison['matched_cases']:,} cases matched by case ID, fixture hashes, and synthetic-data status.</p>"
            f"<p>Timing deltas are included only when platform, architecture, and Node version match.</p>"
            f'<div class="table-wrap"><table><caption>Median metric changes by group</caption>'
            f'<thead><tr><th scope="col">Group</th><th scope="col">Metric</th><th scope="col">Cases</th><th scope="col">Candidate minus baseline</th></tr></thead>'
            f'<tbody>{changes or no_metric_rows}</tbody></table></div>'
            f'<div class="table-wrap"><table><caption>Context byte changes by group</caption>'
            f'<thead><tr><th scope="col">Group</th><th scope="col">Cases</th><th scope="col">Byte change</th><th scope="col">Percent change</th></tr></thead>'
            f'<tbody>{byte_changes or no_byte_rows}</tbody></table></div></section>'
        )
        if "bootstrap" in comparison:
            bootstrap = comparison["bootstrap"]

            def format_interval(values: list[float] | None, *, percent: bool = False) -> str:
                if values is None:
                    return "Not measured"
                if percent:
                    return f"{values[0]:+.1%} to {values[1]:+.1%}"
                return f"{values[0]:+,.2f} to {values[1]:+,.2f}"

            metric_intervals = "".join(
                f'<tr><td>{html.escape(row["group"])}</td><td>{html.escape(row["metric"])}</td>'
                f'<td>{row["case_count"]:,}</td><td>{format_interval(row["interval_95"])}</td></tr>'
                for row in bootstrap["metric_deltas_by_group"]
            )
            byte_intervals = "".join(
                f'<tr><td>{html.escape(row["group"])}</td><td>{row["case_count"]:,}</td>'
                f'<td>{format_interval(row["absolute_delta_interval_95"])}</td>'
                f'<td>{format_interval(row["relative_change_interval_95"], percent=True)}</td></tr>'
                for row in bootstrap["context_bytes_change_by_group"]
            )
            bootstrap_html = (
                '<section><h2>Descriptive bootstrap intervals</h2>'
                f'<p>{html.escape(bootstrap["method"])} Draws: {bootstrap["draws"]:,}. Seed: {bootstrap["seed"]}.</p>'
                '<p>These intervals describe this comparison. They are not a significance test or proof of general performance.</p>'
                '<div class="table-wrap"><table><caption>Metric change percentile intervals, 95%</caption>'
                '<thead><tr><th scope="col">Group</th><th scope="col">Metric</th><th scope="col">Cases</th>'
                '<th scope="col">Interval</th></tr></thead>'
                f'<tbody>{metric_intervals or "<tr><td colspan=\"4\">No compatible metrics</td></tr>"}</tbody></table></div>'
                '<div class="table-wrap"><table><caption>Context byte change percentile intervals, 95%</caption>'
                '<thead><tr><th scope="col">Group</th><th scope="col">Cases</th><th scope="col">Byte delta</th>'
                '<th scope="col">Relative change</th></tr></thead>'
                f'<tbody>{byte_intervals or "<tr><td colspan=\"4\">No compatible byte pairs</td></tr>"}</tbody></table></div></section>'
            )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Context Mode benchmark report</title><style>
body{{font:16px/1.5 system-ui,sans-serif;margin:2rem auto;padding:0 1rem;max-width:960px;color:#18212b}}
h1{{line-height:1.15}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:1rem}}
article,section{{border:1px solid #cbd5df;border-radius:12px;padding:1rem;margin:1rem 0}}
article span{{display:block;color:#586574}}article strong{{display:block;font-size:1.5rem;margin-top:.4rem}}
li{{margin:.45rem 0}}.table-wrap{{overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}
caption{{text-align:left;font-weight:700;padding:.5rem 0}}th,td{{text-align:left;padding:.5rem;border-bottom:1px solid #dce2e8}}
@media(prefers-reduced-motion:reduce){{*{{scroll-behavior:auto!important}}}}
</style></head><body><main><h1>Context Mode benchmark report</h1>
<p>Offline summary of benchmark measurements. No case names or input content appear in this report.</p>
<div class="cards">{card_html}</div>{comparison_html}{bootstrap_html}
<section><h2>Byte reduction by group</h2><div class="table-wrap"><table><caption>Weighted over case medians within each benchmark group</caption>
<thead><tr><th scope="col">Group</th><th scope="col">Cases</th><th scope="col">Byte saving</th><th scope="col">Negative-saving cases</th></tr></thead>
<tbody>{byte_rows or '<tr><td colspan="4">No byte comparisons</td></tr>'}</tbody></table></div></section>
<section><h2>Measurements by group</h2><div class="table-wrap"><table><caption>Median and range of case medians</caption>
<thead><tr><th scope="col">Group</th><th scope="col">Metric</th><th scope="col">Cases</th><th scope="col">Median</th><th scope="col">Minimum</th><th scope="col">Maximum</th></tr></thead>
<tbody>{metric_rows or '<tr><td colspan="6">No successful case metrics</td></tr>'}</tbody></table></div></section>
<section><h2>Limits</h2><ul>{notes}</ul></section></main></body></html>"""
