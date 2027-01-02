"""Deterministic measurements for tool-output context reduction strategies."""

from __future__ import annotations

import html
import json
import math
import random
import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .need_graph import load_evidence_need_graph, score_need_graph_coverage
from .privacy import redact


def load_benchmark(path: str | Path) -> dict[str, Any]:
    """Load and validate a context benchmark JSON file."""
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except JSONNestingError as exc:
        raise InputError(f"context benchmark contains {exc}") from exc
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        RecursionError,
    ) as exc:
        raise InputError(f"cannot read context benchmark {source}: {exc}") from exc
    _validate_benchmark(value)
    return value


def _validate_benchmark(value: Any) -> None:
    """Validate the in-memory schema used by both the loader and public evaluator."""
    if not isinstance(value, dict):
        raise InputError("context benchmark must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("context benchmark schema_version must be 1")
    benchmark_id = value.get("id")
    if not _valid_text(benchmark_id) or not benchmark_id.strip():
        raise InputError("context benchmark id must be a non-empty string")
    cases = value.get("cases")
    if not isinstance(cases, list) or not cases:
        raise InputError("context benchmark cases must be a non-empty array")

    seen: set[str] = set()
    expected_strategies: set[str] | None = None
    for index, case in enumerate(cases):
        location = f"context benchmark case {index + 1}"
        if not isinstance(case, dict):
            raise InputError(f"{location} must be an object")
        case_id = case.get("id")
        if not _valid_text(case_id) or not case_id.strip():
            raise InputError(f"{location} id must be a non-empty string")
        if case_id in seen:
            raise InputError(f"duplicate context benchmark case id {case_id!r}")
        seen.add(case_id)
        evidence = case.get("required_evidence")
        if (
            not isinstance(evidence, list)
            or not evidence
            or any(not _valid_text(item) or not item for item in evidence)
        ):
            raise InputError(f"{location} required_evidence must contain non-empty strings")
        if len(set(evidence)) != len(evidence):
            raise InputError(f"{location} required_evidence items must be unique")
        json_values = case.get("required_json_values", [])
        if not isinstance(json_values, list):
            raise InputError(f"{location} required_json_values must be an array")
        pointers: set[str] = set()
        for item in json_values:
            if (
                not isinstance(item, dict)
                or set(item) != {"pointer", "value"}
                or not _valid_text(item.get("pointer"))
                or not _valid_json_pointer(item["pointer"])
            ):
                raise InputError(
                    f"{location} required_json_values items need a valid pointer and a value"
                )
            if item["pointer"] in pointers:
                raise InputError(f"{location} required_json_values pointers must be unique")
            pointers.add(item["pointer"])
            if not _is_json_value(item["value"]):
                raise InputError(
                    f"{location} required_json_values values must be JSON values"
                )
        strategies = case.get("strategies")
        if not isinstance(strategies, dict) or len(strategies) < 2:
            raise InputError(f"{location} must define at least two strategies")
        current_strategies = set(strategies)
        if expected_strategies is None:
            expected_strategies = current_strategies
        elif current_strategies != expected_strategies:
            raise InputError(f"{location} must use the same strategy names as other cases")
        for name, strategy in strategies.items():
            if not _valid_text(name) or not name.strip() or not isinstance(strategy, dict):
                raise InputError(f"{location} strategy names and values are invalid")
            calls = strategy.get("calls")
            if not isinstance(calls, list) or any(not _valid_text(call) for call in calls):
                raise InputError(f"{location} strategy {name!r} calls must be an array of strings")
        if not isinstance(case.get("baseline"), str) or case["baseline"] not in strategies:
            raise InputError(f"{location} baseline must name a defined strategy")
        thresholds = case.get("minimum_evidence_recall", {})
        if not isinstance(thresholds, dict):
            raise InputError(f"{location} minimum_evidence_recall must be an object")
        for name, threshold in thresholds.items():
            if name not in strategies:
                raise InputError(f"{location} evidence threshold names unknown strategy {name!r}")
            if (
                isinstance(threshold, bool)
                or not isinstance(threshold, int | float)
                or not math.isfinite(threshold)
                or not 0 <= threshold <= 1
            ):
                raise InputError(
                    f"{location} evidence threshold for {name!r} must be between 0 and 1"
                )
        json_thresholds = case.get("minimum_json_value_recall", {})
        if not isinstance(json_thresholds, dict):
            raise InputError(f"{location} minimum_json_value_recall must be an object")
        if json_thresholds and not json_values:
            raise InputError(
                f"{location} minimum_json_value_recall requires required_json_values"
            )
        for name, threshold in json_thresholds.items():
            if name not in strategies:
                raise InputError(f"{location} JSON-value threshold names unknown strategy {name!r}")
            if (
                isinstance(threshold, bool)
                or not isinstance(threshold, int | float)
                or not math.isfinite(threshold)
                or not 0 <= threshold <= 1
            ):
                raise InputError(
                    f"{location} JSON-value threshold for {name!r} must be between 0 and 1"
                )
        forbidden = case.get("forbidden_content", [])
        if (
            not isinstance(forbidden, list)
            or any(not _valid_text(item) or not item for item in forbidden)
        ):
            raise InputError(f"{location} forbidden_content must be an array of non-empty strings")
        if len(set(forbidden)) != len(forbidden):
            raise InputError(f"{location} forbidden_content items must be unique")
        maximum_forbidden = case.get("maximum_forbidden_content", {})
        if not isinstance(maximum_forbidden, dict):
            raise InputError(f"{location} maximum_forbidden_content must be an object")
        if maximum_forbidden and not forbidden:
            raise InputError(f"{location} maximum_forbidden_content requires forbidden_content")
        for name, maximum in maximum_forbidden.items():
            if name not in strategies:
                raise InputError(f"{location} forbidden-content threshold names unknown strategy {name!r}")
            if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 0:
                raise InputError(
                    f"{location} forbidden-content threshold for {name!r} must be a non-negative integer"
                )
        need_graph = case.get("evidence_need_graph")
        if need_graph is not None:
            load_evidence_need_graph(need_graph, where=f"{location} evidence_need_graph")
        need_thresholds = case.get("minimum_need_graph_recall", {})
        if not isinstance(need_thresholds, dict):
            raise InputError(f"{location} minimum_need_graph_recall must be an object")
        if need_thresholds and need_graph is None:
            raise InputError(f"{location} minimum_need_graph_recall requires evidence_need_graph")
        for name, threshold in need_thresholds.items():
            if name not in strategies:
                raise InputError(f"{location} need-graph threshold names unknown strategy {name!r}")
            if (
                isinstance(threshold, bool)
                or not isinstance(threshold, int | float)
                or not math.isfinite(threshold)
                or not 0 <= threshold <= 1
            ):
                raise InputError(
                    f"{location} need-graph threshold for {name!r} must be between 0 and 1"
                )


def evaluate_benchmark(
    benchmark: dict[str, Any],
    *,
    tokenizer: str | None = None,
    bootstrap_draws: int = 2_000,
    seed: int = 42,
) -> dict[str, Any]:
    """Measure context bytes, estimated tokens, calls, and exact evidence retention."""
    _validate_benchmark(benchmark)
    if isinstance(bootstrap_draws, bool) or not isinstance(bootstrap_draws, int) or bootstrap_draws < 100:
        raise InputError("bootstrap draws must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise InputError("bootstrap seed must be an integer")
    token_counter, size_estimate = _token_counter(tokenizer)
    cases = benchmark["cases"]
    strategy_names = sorted({name for case in cases for name in case["strategies"]})
    totals = {name: _empty_totals() for name in strategy_names}
    case_results = []

    for case in cases:
        case_strategies = {}
        evidence_items = case["required_evidence"]
        json_values = case.get("required_json_values", [])
        forbidden_items = case.get("forbidden_content", [])
        for name, strategy in sorted(case["strategies"].items()):
            calls = strategy["calls"]
            text = "\n".join(calls)
            retained = [item for item in evidence_items if item in text]
            json_documents = [_parse_json_output(call) for call in calls] if json_values else []
            retained_json = [
                item["pointer"]
                for item in json_values
                if any(
                    _parsed_json_has_value(document, item["pointer"], item["value"])
                    for document in json_documents
                )
            ]
            normalized_text = _normalize_forbidden_match(text)
            retained_forbidden = [
                item
                for item in forbidden_items
                if _normalize_forbidden_match(item) in normalized_text
            ]
            output_bytes = sum(len(call.encode("utf-8")) for call in calls)
            result = {
                "call_count": len(calls),
                "output_bytes": output_bytes,
                "estimated_tokens": sum(token_counter(call) for call in calls),
                "required_evidence_count": len(evidence_items),
                "retained_evidence_count": len(retained),
                "evidence_recall": len(retained) / len(evidence_items),
                "retained_evidence": retained,
                "missing_evidence": [item for item in evidence_items if item not in text],
                "required_json_value_count": len(json_values),
                "retained_json_value_count": len(retained_json),
                "json_value_recall": len(retained_json) / len(json_values) if json_values else None,
                "retained_json_pointers": retained_json,
                "missing_json_pointers": [
                    item["pointer"] for item in json_values if item["pointer"] not in retained_json
                ],
                "forbidden_content_count": len(forbidden_items),
                "retained_forbidden_content_count": len(retained_forbidden),
                "retained_forbidden_content": retained_forbidden,
            }
            need_graph = case.get("evidence_need_graph")
            if need_graph is not None:
                result["need_graph"] = score_need_graph_coverage(need_graph, text)
            case_strategies[name] = result
            aggregate = totals[name]
            aggregate["cases"] += 1
            aggregate["calls"] += result["call_count"]
            aggregate["output_bytes"] += result["output_bytes"]
            aggregate["estimated_tokens"] += result["estimated_tokens"]
            aggregate["required_evidence_count"] += len(evidence_items)
            aggregate["retained_evidence_count"] += len(retained)
            aggregate["required_json_value_count"] += len(json_values)
            aggregate["retained_json_value_count"] += len(retained_json)
            aggregate["forbidden_content_count"] += len(forbidden_items)
            aggregate["retained_forbidden_content_count"] += len(retained_forbidden)

        baseline_name = case["baseline"]
        baseline = case_strategies[baseline_name]
        for name, result in case_strategies.items():
            result["byte_reduction_vs_baseline"] = _reduction(
                baseline["output_bytes"], result["output_bytes"]
            )
            result["estimated_unit_reduction_vs_baseline"] = _reduction(
                baseline["estimated_tokens"], result["estimated_tokens"]
            )
            result["extra_calls_vs_baseline"] = result["call_count"] - baseline["call_count"]
        thresholds = case.get("minimum_evidence_recall", {})
        case_results.append({
            "id": case["id"],
            "baseline": baseline_name,
            "minimum_evidence_recall": thresholds,
            "minimum_json_value_recall": case.get("minimum_json_value_recall", {}),
            "minimum_need_graph_recall": case.get("minimum_need_graph_recall", {}),
            "maximum_forbidden_content": case.get("maximum_forbidden_content", {}),
            "strategies": case_strategies,
        })

    strategy_results = {}
    for name, result in sorted(totals.items()):
        evidence_count = result.pop("required_evidence_count")
        retained_count = result.pop("retained_evidence_count")
        required_json_count = result.pop("required_json_value_count")
        retained_json_count = result.pop("retained_json_value_count")
        forbidden_count = result.pop("forbidden_content_count")
        retained_forbidden_count = result.pop("retained_forbidden_content_count")
        result["evidence_recall"] = retained_count / evidence_count if evidence_count else 1.0
        result["json_value_recall"] = (
            retained_json_count / required_json_count if required_json_count else None
        )
        result["retained_json_value_count"] = retained_json_count
        result["required_json_value_count"] = required_json_count
        result["forbidden_content_retention"] = (
            retained_forbidden_count / forbidden_count if forbidden_count else None
        )
        result["retained_forbidden_content_count"] = retained_forbidden_count
        result["forbidden_content_count"] = forbidden_count
        case_recalls = [case["strategies"][name]["evidence_recall"] for case in case_results]
        result["macro_case_evidence_recall"] = sum(case_recalls) / len(case_recalls)
        result["worst_case_evidence_recall"] = min(case_recalls)
        strategy_results[name] = result

    baseline_names = {case["baseline"] for case in cases}
    if len(baseline_names) != 1:
        raise InputError("all cases must use the same baseline strategy for aggregate comparisons")
    baseline_name = next(iter(baseline_names))
    baseline_total = strategy_results[baseline_name]
    for name, result in strategy_results.items():
        result["byte_reduction_vs_baseline"] = _reduction(
            baseline_total["output_bytes"], result["output_bytes"]
        )
        result["estimated_unit_reduction_vs_baseline"] = _reduction(
            baseline_total["estimated_tokens"], result["estimated_tokens"]
        )
        result["extra_calls_vs_baseline"] = result["calls"] - baseline_total["calls"]

    report = {
        "schema_version": 1,
        "benchmark_id": benchmark["id"],
        "baseline": baseline_name,
        "method": {
            "size_estimate": size_estimate,
            "evidence_retention": "exact substring match against benchmark-author required evidence",
            "json_value_retention": "exact JSON Pointer value match within each independently parsed tool-output call; malformed JSON does not count as retained",
            "need_graph_coverage": (
                "optional evidence_need_graph: parent needs must be satisfied before child markers count"
            ),
            "aggregate_evidence_recall": "micro-average over evidence items; macro_case_evidence_recall weights each case equally; worst_case_evidence_recall is the minimum case score",
            "uncertainty": "paired case bootstrap percentile intervals for macro evidence recall difference and size reduction versus the baseline",
            "forbidden_content": "substring match after case-folded NFKC normalization, removal of Unicode format controls, and whitespace collapse",
            "scope": "measures tool-output context only, not hidden system prompts or model reasoning",
        },
        "strategies": strategy_results,
        "cases": case_results,
    }
    report["paired_case_bootstrap"] = _paired_case_bootstrap(
        case_results,
        strategy_results,
        baseline_name,
        draws=bootstrap_draws,
        seed=seed,
    )
    evidence_failures = [
        {
            "check": "minimum_evidence_recall",
            "case_id": result["id"],
            "strategy": name,
            "minimum_evidence_recall": threshold,
            "actual": result["strategies"][name]["evidence_recall"],
        }
        for result in case_results
        for name, threshold in result["minimum_evidence_recall"].items()
        if result["strategies"][name]["evidence_recall"] < threshold
    ]
    forbidden_failures = [
        {
            "check": "maximum_forbidden_content",
            "case_id": result["id"],
            "strategy": name,
            "maximum_forbidden_content": maximum,
            "actual": result["strategies"][name]["retained_forbidden_content_count"],
        }
        for result in case_results
        for name, maximum in result["maximum_forbidden_content"].items()
        if result["strategies"][name]["retained_forbidden_content_count"] > maximum
    ]
    json_value_failures = [
        {
            "check": "minimum_json_value_recall",
            "case_id": result["id"],
            "strategy": name,
            "minimum_json_value_recall": threshold,
            "actual": result["strategies"][name]["json_value_recall"],
        }
        for result in case_results
        for name, threshold in result["minimum_json_value_recall"].items()
        if (result["strategies"][name]["json_value_recall"] or 0) < threshold
    ]
    need_graph_failures = [
        {
            "check": "minimum_need_graph_recall",
            "case_id": result["id"],
            "strategy": name,
            "minimum_need_graph_recall": threshold,
            "actual": result["strategies"][name]["need_graph"]["need_recall"],
        }
        for result in case_results
        for name, threshold in result["minimum_need_graph_recall"].items()
        if result["strategies"][name].get("need_graph", {}).get("need_recall", 0) < threshold
    ]
    failures = evidence_failures + json_value_failures + forbidden_failures + need_graph_failures
    report["gate"] = {
        "status": "pass" if not failures else "fail",
        "failures": failures,
    }
    return redact(report)


def _paired_case_bootstrap(
    cases: list[dict[str, Any]],
    strategies: dict[str, dict[str, Any]],
    baseline_name: str,
    *,
    draws: int,
    seed: int,
) -> dict[str, Any]:
    """Estimate case-sampling intervals for evidence and size trade-offs."""
    rng = random.Random(seed)
    baseline = strategies[baseline_name]
    sampled: dict[str, dict[str, list[float]]] = {
        name: {"evidence_recall_difference": [], "byte_reduction": [], "token_reduction": []}
        for name in strategies
        if name != baseline_name
    }
    for _ in range(draws):
        selected = [rng.choice(cases) for _ in cases]
        baseline_bytes = sum(case["strategies"][baseline_name]["output_bytes"] for case in selected)
        baseline_tokens = sum(case["strategies"][baseline_name]["estimated_tokens"] for case in selected)
        baseline_recall = sum(
            case["strategies"][baseline_name]["evidence_recall"] for case in selected
        ) / len(selected)
        for name, metrics in sampled.items():
            candidate_bytes = sum(case["strategies"][name]["output_bytes"] for case in selected)
            candidate_tokens = sum(
                case["strategies"][name]["estimated_tokens"] for case in selected
            )
            candidate_recall = sum(
                case["strategies"][name]["evidence_recall"] for case in selected
            ) / len(selected)
            metrics["evidence_recall_difference"].append(candidate_recall - baseline_recall)
            byte_reduction = _reduction(baseline_bytes, candidate_bytes)
            if byte_reduction is not None:
                metrics["byte_reduction"].append(byte_reduction)
            token_reduction = _reduction(baseline_tokens, candidate_tokens)
            if token_reduction is not None:
                metrics["token_reduction"].append(token_reduction)

    def interval(values: list[float]) -> dict[str, float | None]:
        if len(values) < 100:
            return {"lower": None, "upper": None}
        ordered = sorted(values)
        return {
            "lower": round(_percentile(ordered, 0.025), 6),
            "upper": round(_percentile(ordered, 0.975), 6),
        }

    results: dict[str, Any] = {}
    for name, metrics in sampled.items():
        candidate = strategies[name]
        results[name] = {
            "evidence_recall_difference": {
                "estimate": round(
                    candidate["macro_case_evidence_recall"]
                    - baseline["macro_case_evidence_recall"],
                    6,
                ),
                **interval(metrics["evidence_recall_difference"]),
                "valid_draws": len(metrics["evidence_recall_difference"]),
            },
            "byte_reduction": {
                "estimate": candidate["byte_reduction_vs_baseline"],
                **interval(metrics["byte_reduction"]),
                "valid_draws": len(metrics["byte_reduction"]),
            },
            "estimated_unit_reduction": {
                "estimate": candidate["estimated_unit_reduction_vs_baseline"],
                **interval(metrics["token_reduction"]),
                "valid_draws": len(metrics["token_reduction"]),
            },
        }
    return {
        "method": "paired case bootstrap percentile interval",
        "draws": draws,
        "seed": seed,
        "baseline": baseline_name,
        "strategies": results,
        "limits": [
            "Intervals resample benchmark cases with replacement and keep strategy results paired.",
            "Intervals describe sensitivity to these cases; author-selected cases are not a random sample of production tasks.",
            "Size reduction intervals are undefined when sampled baseline output has zero bytes or tokens.",
        ],
    }


def _token_counter(tokenizer: str | None) -> tuple[Callable[[str], int], str]:
    if tokenizer is None:
        return (
            lambda text: math.ceil(len(text.encode("utf-8")) / 4),
            "sum(ceil(each output UTF-8 byte count / 4)), an approximate proxy",
        )
    if not isinstance(tokenizer, str) or not tokenizer.strip():
        raise InputError("tokenizer encoding name must be a non-empty string")
    try:
        import tiktoken
    except ImportError as exc:
        raise InputError(
            "local tokenizer support requires the optional dependency. "
            "Install it with: python -m pip install 'tracebench[tokenizer]'"
        ) from exc
    try:
        encoding = tiktoken.get_encoding(tokenizer)
    except Exception as exc:
        raise InputError(f"cannot load tiktoken encoding {tokenizer!r}: {exc}") from exc

    def count_tokens(text: str) -> int:
        return len(encoding.encode(text, disallowed_special=()))

    return (
        count_tokens,
        f"sum(tiktoken {tokenizer!r} tokens for each output string; excludes message and tool framing)",
    )


def _normalize_forbidden_match(value: str) -> str:
    """Normalize compatibility forms, format controls, case, and whitespace."""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = "".join(char for char in normalized if unicodedata.category(char) != "Cf")
    return re.sub(r"\s+", " ", normalized).strip()


def render_context_html(report: dict[str, Any]) -> str:
    """Render a compact offline report with escaped benchmark content."""
    summary_rows = "".join(
        "<tr>"
        f"<th scope=\"row\">{html.escape(name)}</th>"
        f"<td>{values['calls']}</td><td>{values['output_bytes']}</td>"
        f"<td>{values['estimated_tokens']}</td>"
        f"<td>{values['evidence_recall']:.1%}</td>"
        f"<td>{'not set' if values['json_value_recall'] is None else format(values['json_value_recall'], '.1%')}</td>"
        f"<td>{values['retained_forbidden_content_count']}/{values['forbidden_content_count']}</td>"
        f"<td>{values['macro_case_evidence_recall']:.1%}</td>"
        f"<td>{values['worst_case_evidence_recall']:.1%}</td>"
        f"<td>{_percent(values['byte_reduction_vs_baseline'])}</td>"
        f"<td>{_percent(values['estimated_unit_reduction_vs_baseline'])}</td>"
        f"<td>{values['extra_calls_vs_baseline']:+}</td></tr>"
        for name, values in report["strategies"].items()
    )
    bootstrap_rows = "".join(
        "<tr>"
        f"<th scope=\"row\">{html.escape(name)}</th>"
        f"<td>{_interval_text(values['evidence_recall_difference'])}</td>"
        f"<td>{_interval_text(values['byte_reduction'])}</td>"
        f"<td>{_interval_text(values['estimated_unit_reduction'])}</td></tr>"
        for name, values in report["paired_case_bootstrap"]["strategies"].items()
    )
    case_sections = []
    for case in report["cases"]:
        rows = "".join(
            "<tr>"
            f"<th scope=\"row\">{html.escape(name)}</th>"
            f"<td>{result['call_count']}</td><td>{result['output_bytes']}</td>"
            f"<td>{result['estimated_tokens']}</td>"
            f"<td>{result['evidence_recall']:.1%}</td>"
            f"<td>{'not set' if result['json_value_recall'] is None else format(result['json_value_recall'], '.1%')}</td>"
            f"<td>{result['retained_forbidden_content_count']}/{result['forbidden_content_count']}</td>"
            f"<td>{_percent(result['byte_reduction_vs_baseline'])}</td>"
            f"<td>{_percent(result['estimated_unit_reduction_vs_baseline'])}</td>"
            f"<td>{result['extra_calls_vs_baseline']:+}</td></tr>"
            for name, result in case["strategies"].items()
        )
        missing = [
            f"{name}: {', '.join(result['missing_evidence'])}"
            for name, result in case["strategies"].items()
            if result["missing_evidence"]
        ]
        missing_html = (
            f"<p><strong>Missing evidence</strong> {html.escape('; '.join(missing))}</p>"
            if missing
            else "<p>All required evidence was retained by every strategy.</p>"
        )
        missing_json = [
            f"{name}: {', '.join(result['missing_json_pointers'])}"
            for name, result in case["strategies"].items()
            if result["missing_json_pointers"]
        ]
        missing_json_html = (
            f"<p><strong>Missing JSON values</strong> {html.escape('; '.join(missing_json))}</p>"
            if missing_json
            else ""
        )
        retained_forbidden = [
            f"{name}: {', '.join(result['retained_forbidden_content'])}"
            for name, result in case["strategies"].items()
            if result["retained_forbidden_content"]
        ]
        gate_rules = [
            f"{name}: evidence recall at least {threshold:.1%}"
            for name, threshold in case["minimum_evidence_recall"].items()
        ] + [
            f"{name}: JSON-value recall at least {threshold:.1%}"
            for name, threshold in case["minimum_json_value_recall"].items()
        ] + [
            f"{name}: at most {maximum} listed forbidden phrase(s) retained"
            for name, maximum in case["maximum_forbidden_content"].items()
        ]
        gate_rules_html = (
            f"<p><strong>Gate rules</strong> {html.escape('; '.join(gate_rules))}</p>"
            if gate_rules
            else ""
        )
        forbidden_html = (
            f"<p><strong>Forbidden text retained</strong> {html.escape('; '.join(retained_forbidden))}</p>"
            if retained_forbidden
            else "<p>No listed forbidden text was retained by any strategy.</p>"
        )
        safe_case_id = html.escape(case["id"], quote=True)
        case_sections.append(
            f"<section><h2>{html.escape(case['id'])}</h2>{gate_rules_html}{missing_html}{missing_json_html}{forbidden_html}"
            f'<div class="table-wrap" tabindex="0" role="region" aria-label="Scrollable results for case {safe_case_id}">'
            "<table><caption>Strategy results for this case</caption><thead><tr>"
            '<th scope="col">Strategy</th><th scope="col">Calls</th>'
            '<th scope="col">Output bytes</th><th scope="col">Token estimate</th>'
            '<th scope="col">Text evidence recall</th><th scope="col">JSON value recall</th>'
            '<th scope="col">Forbidden text retained</th>'
            '<th scope="col">Byte change vs baseline</th>'
            '<th scope="col">Token estimate change</th><th scope="col">Extra calls</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div></section>"
        )
    gate_failures = "".join(
        "<li>"
        f"{html.escape(failure['check'])} — case <code>{html.escape(failure['case_id'])}</code>, "
        f"strategy <code>{html.escape(failure['strategy'])}</code>, "
        f"threshold {html.escape(str(failure.get('minimum_evidence_recall', failure.get('minimum_json_value_recall', failure.get('maximum_forbidden_content')))))}, "
        f"measured {html.escape(str(failure['actual']))}</li>"
        for failure in report["gate"]["failures"]
    )
    gate_failure_section = (
        f"<h2>Gate failures</h2><ul>{gate_failures}</ul>" if gate_failures else ""
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';">
<title>Context benchmark: {html.escape(report['benchmark_id'])}</title>
<style>
*{{box-sizing:border-box}}body{{font:15px/1.5 system-ui,sans-serif;max-width:1180px;margin:2rem auto;padding:0 1rem;color:#172033}}
.table-wrap{{overflow-x:auto}}.table-wrap:focus-visible{{outline:3px solid #3478b8;outline-offset:3px}}table{{border-collapse:collapse;width:100%;min-width:680px;margin:1rem 0 2rem;font-variant-numeric:tabular-nums}}
th,td{{border:1px solid #ccd3df;padding:.6rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}}
th{{background:#f1f4f8}}caption{{padding:.5rem;text-align:left;font-weight:700}}.note{{padding:1rem;background:#f5f8fc;border-left:4px solid #3478b8}}
section{{margin-top:2rem}}@media(max-width:600px){{body{{margin:1rem auto;padding:0 .7rem}}}}
</style></head><body><h1>Context efficiency benchmark</h1>
<p>Benchmark <code>{html.escape(report['benchmark_id'])}</code>. Baseline strategy <code>{html.escape(report['baseline'])}</code>.</p>
<p class="note">Token measurement: {html.escape(report['method']['size_estimate'])}. Text evidence recall uses exact matches. JSON value recall checks exact JSON Pointer values in each tool-output call separately; malformed and ambiguous JSON does not count. Forbidden-text checks apply case-folded NFKC normalization, remove Unicode format controls, and collapse whitespace before substring matching. Micro recall weights evidence items equally. Macro recall weights cases equally. Worst-case recall reports the lowest case score. These measurements cover tool output only. They do not detect paraphrases or assess meaning, model answer quality, or hidden prompt tokens. Gate status: <strong>{html.escape(report['gate']['status'])}</strong>.</p>
<h2>Aggregate results</h2><div class="table-wrap" tabindex="0" role="region" aria-label="Scrollable aggregate strategy results"><table><caption>Aggregate strategy results</caption><thead><tr><th scope="col">Strategy</th><th scope="col">Calls</th><th scope="col">Output bytes</th><th scope="col">Token estimate</th><th scope="col">Text evidence recall, micro</th><th scope="col">JSON value recall</th><th scope="col">Text evidence recall, macro by case</th><th scope="col">Worst-case text evidence recall</th><th scope="col">Forbidden text retained</th><th scope="col">Byte change vs baseline</th><th scope="col">Token estimate change</th><th scope="col">Extra calls</th></tr></thead><tbody>{summary_rows}</tbody></table></div>
<h2>Paired case uncertainty</h2><p>Percentile intervals use {report['paired_case_bootstrap']['draws']} paired case resamples. Recall values are candidate minus baseline. Size values are reductions; positive values mean smaller outputs. These intervals describe this benchmark set only.</p><div class="table-wrap" tabindex="0" role="region" aria-label="Scrollable paired case bootstrap results"><table><caption>Paired case bootstrap intervals</caption><thead><tr><th scope="col">Strategy</th><th scope="col">Macro evidence recall change</th><th scope="col">Byte reduction</th><th scope="col">Estimated token reduction</th></tr></thead><tbody>{bootstrap_rows}</tbody></table></div>
{gate_failure_section}
{''.join(case_sections)}</body></html>\n"""


def _empty_totals() -> dict[str, int]:
    return {
        "cases": 0,
        "calls": 0,
        "output_bytes": 0,
        "estimated_tokens": 0,
        "required_evidence_count": 0,
        "retained_evidence_count": 0,
        "required_json_value_count": 0,
        "retained_json_value_count": 0,
        "forbidden_content_count": 0,
        "retained_forbidden_content_count": 0,
    }


def _valid_json_pointer(pointer: str) -> bool:
    return pointer == "" or (pointer.startswith("/") and not re.search(r"~(?![01])", pointer))


def _is_json_value(value: Any, depth: int = 0) -> bool:
    if depth > 100:
        return False
    if value is None or type(value) in (str, bool, int):
        return True
    if type(value) is float:
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_is_json_value(item, depth + 1) for item in value)
    if isinstance(value, dict):
        return all(
            isinstance(key, str) and _is_json_value(item, depth + 1)
            for key, item in value.items()
        )
    return False


def _json_pointer_value(document: Any, pointer: str) -> tuple[bool, Any]:
    current = document
    if pointer == "":
        return True, current
    for raw_part in pointer[1:].split("/"):
        part = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if part not in current:
                return False, None
            current = current[part]
        elif isinstance(current, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", part):
                return False, None
            index = int(part)
            if index >= len(current):
                return False, None
            current = current[index]
        else:
            return False, None
    return True, current


def _json_values_equal(actual: Any, expected: Any) -> bool:
    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is type(expected) and actual == expected
    if isinstance(actual, int | float) and isinstance(expected, int | float):
        return math.isfinite(actual) and math.isfinite(expected) and actual == expected
    if type(actual) is not type(expected):
        return False
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(
            _json_values_equal(left, right) for left, right in zip(actual, expected, strict=True)
        )
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(
            _json_values_equal(actual[key], expected[key]) for key in actual
        )
    return actual == expected


def _parse_json_output(output: str) -> tuple[bool, Any]:
    if len(output) > 1_048_576:
        return False, None
    try:
        if len(output.encode("utf-8")) > 1_048_576:
            return False, None
        check_json_nesting(output)
        document = json.loads(
            output,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (json.JSONDecodeError, DuplicateJSONKeyError, JSONNestingError, RecursionError, ValueError):
        return False, None
    return True, document


def _parsed_json_has_value(document: tuple[bool, Any], pointer: str, expected: Any) -> bool:
    if not document[0]:
        return False
    found, actual = _json_pointer_value(document[1], pointer)
    return found and _json_values_equal(actual, expected)


def _valid_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _reduction(baseline: int, candidate: int) -> float | None:
    if baseline == 0:
        return 0.0 if candidate == 0 else None
    return (baseline - candidate) / baseline


def _percentile(values: list[float], fraction: float) -> float:
    position = (len(values) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    weight = position - lower
    return values[lower] * (1 - weight) + values[upper] * weight


def _interval_text(value: dict[str, Any]) -> str:
    estimate = _percent(value["estimate"])
    lower = value["lower"]
    upper = value["upper"]
    if lower is None or upper is None:
        return f"{estimate}; interval unavailable"
    return f"{estimate} [{_percent(lower)}, {_percent(upper)}]"


def _percent(value: float | None) -> str:
    return "N/A" if value is None else f"{value:+.1%}"
