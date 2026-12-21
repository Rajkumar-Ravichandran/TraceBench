"""Summarize published Hindsight system benchmark results without ranking unlike tasks."""

from __future__ import annotations

import html
import json
import math
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)

MAX_INPUT_BYTES = 10 * 1024 * 1024
MAX_ROWS = 500
MAX_OPERATIONS = 25
MAX_CATEGORIES = 100


def _text(value: Any, field: str, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{field} must be a non-empty string")
    return value.strip()


def _count(value: Any, field: str, *, optional: bool = False) -> int | None:
    if value is None and optional:
        return None
    if type(value) is not int or value < 0:
        raise InputError(f"{field} must be a non-negative integer")
    return value


def _money(value: Any, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InputError(f"{field} must be a finite non-negative number or null")
    amount = float(value)
    if not math.isfinite(amount) or amount < 0:
        raise InputError(f"{field} must be a finite non-negative number or null")
    return amount


def _read(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(f"Hindsight benchmark results exceed {MAX_INPUT_BYTES} bytes")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except JSONNestingError as exc:
        raise InputError(f"Hindsight benchmark results contain {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError, RecursionError) as exc:
        raise InputError(f"cannot read Hindsight benchmark results {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError("Hindsight benchmark results must be a JSON object")
    rows = value.get("rows")
    if not isinstance(rows, list) or not rows or len(rows) > MAX_ROWS:
        raise InputError(f"Hindsight benchmark rows must contain 1 to {MAX_ROWS} entries")
    return value


def _category_results(value: Any, field: str) -> dict[str, dict[str, Any]]:
    if value is None:
        return {}
    if not isinstance(value, dict) or len(value) > MAX_CATEGORIES:
        raise InputError(f"{field} must be an object with at most {MAX_CATEGORIES} categories")
    result = {}
    for name, category in value.items():
        label = _text(name, f"{field} category name")
        if not isinstance(category, dict):
            raise InputError(f"{field}.{label} must be an object")
        passed = _count(category.get("passed"), f"{field}.{label}.passed")
        total = _count(category.get("total"), f"{field}.{label}.total")
        if total == 0 or passed > total:
            raise InputError(f"{field}.{label} must satisfy 0 <= passed <= total and total > 0")
        failed = category.get("failed", [])
        if not isinstance(failed, list) or any(not isinstance(item, str) for item in failed):
            raise InputError(f"{field}.{label}.failed must be an array of strings")
        result[label] = {
            "passed": passed,
            "total": total,
            "pass_rate": passed / total,
            "failed_count": len(failed),
        }
    return result


def _operation_results(value: Any, field: str) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict) or not value or len(value) > MAX_OPERATIONS:
        raise InputError(f"{field} must be an object with 1 to {MAX_OPERATIONS} operations")
    result = {}
    for name, operation in value.items():
        label = _text(name, f"{field} operation name")
        if not isinstance(operation, dict):
            raise InputError(f"{field}.{label} must be an object")
        passed = _count(operation.get("passed"), f"{field}.{label}.passed")
        total = _count(operation.get("total"), f"{field}.{label}.total")
        if total == 0 or passed > total:
            raise InputError(f"{field}.{label} must satisfy 0 <= passed <= total and total > 0")
        result[label] = {
            "passed": passed,
            "total": total,
            "pass_rate": passed / total,
            "cost_usd": _money(operation.get("cost_usd"), f"{field}.{label}.cost_usd"),
            "calls": _count(operation.get("calls"), f"{field}.{label}.calls", optional=True),
            "input_tokens": _count(
                operation.get("input_tokens"), f"{field}.{label}.input_tokens", optional=True
            ),
            "output_tokens": _count(
                operation.get("output_tokens"), f"{field}.{label}.output_tokens", optional=True
            ),
            "decision_calls": _count(
                operation.get("decision_calls"), f"{field}.{label}.decision_calls", optional=True
            ),
            "decision_input_tokens": _count(
                operation.get("decision_input_tokens"),
                f"{field}.{label}.decision_input_tokens",
                optional=True,
            ),
            "decision_cost_usd": _money(
                operation.get("decision_cost_usd"), f"{field}.{label}.decision_cost_usd"
            ),
            "categories": _category_results(
                operation.get("categories"), f"{field}.{label}.categories"
            ),
        }
    return result


def evaluate_hindsight_benchmark(path: Path) -> dict[str, Any]:
    """Read a Hindsight results.json snapshot and keep operation scores separate."""
    source = _read(path)
    models = []
    operations: set[str] = set()
    for index, row in enumerate(source["rows"], 1):
        field = f"Hindsight benchmark row {index}"
        if not isinstance(row, dict):
            raise InputError(f"{field} must be an object")
        model = _text(row.get("model"), f"{field}.model")
        provider = _text(row.get("provider"), f"{field}.provider")
        decision = row.get("decision")
        decision_model = None
        decision_provider = None
        if decision is not None:
            if not isinstance(decision, dict):
                raise InputError(f"{field}.decision must be an object or null")
            decision_model = _text(decision.get("model"), f"{field}.decision.model")
            decision_provider = _text(
                decision.get("provider"), f"{field}.decision.provider", optional=True
            )
        metadata = row.get("source", {})
        if not isinstance(metadata, dict):
            raise InputError(f"{field}.source must be an object")
        run_date = _text(metadata.get("ran"), f"{field}.source.ran", optional=True)
        judge = _text(metadata.get("judge"), f"{field}.source.judge", optional=True)
        repeats = _count(metadata.get("repeats"), f"{field}.source.repeats", optional=True)
        if repeats == 0:
            raise InputError(f"{field}.source.repeats must be a positive integer")
        operation_results = _operation_results(row.get("operations"), f"{field}.operations")
        operations.update(operation_results)
        models.append(
            {
                "snapshot_row": index,
                "model": model,
                "provider": provider,
                "decision_model": decision_model,
                "decision_provider": decision_provider,
                "run_date": run_date,
                "judge": judge,
                "repeats": repeats,
                "operations": operation_results,
            }
        )
    return {
        "source": "Hindsight benchmark results snapshot",
        "models": len(models),
        "operation_names": sorted(operations),
        "rows": models,
        "interpretation_limits": [
            "Results are publisher-provided benchmark outputs. TraceBench does not reproduce the runs.",
            "Operation scores use different task sets. TraceBench does not combine them into one score.",
            "Missing operations are not zero scores. Cost and token values are reported as supplied.",
            "Category failure names are omitted. Only category counts are included.",
        ],
    }


def _display(value: Any) -> str:
    return "Not reported" if value is None else str(value)


def render_hindsight_benchmark_html(report: dict[str, Any]) -> str:
    rows = []
    for model in report["rows"]:
        for operation, metrics in model["operations"].items():
            categories = ", ".join(
                f"{name} {_display(item['passed'])}/{_display(item['total'])}"
                for name, item in sorted(metrics["categories"].items())
            ) or "Not reported"
            rows.append(
                "<tr>"
                f"<td>{model['snapshot_row']}</td>"
                f"<td>{html.escape(model['provider'])}</td>"
                f"<td>{html.escape(model['model'])}</td>"
                f"<td>{html.escape(_display(model['decision_model']))}</td>"
                f"<td>{html.escape(_display(model['run_date']))}</td>"
                f"<td>{html.escape(_display(model['judge']))}</td>"
                f"<td>{html.escape(_display(model['repeats']))}</td>"
                f"<td>{html.escape(operation)}</td>"
                f"<td>{metrics['passed']}/{metrics['total']}</td>"
                f"<td>{metrics['pass_rate']:.1%}</td>"
                f"<td>{html.escape(_display(metrics['cost_usd']))}</td>"
                f"<td>{html.escape(_display(metrics['calls']))}</td>"
                f"<td>{html.escape(_display(metrics['input_tokens']))}</td>"
                f"<td>{html.escape(_display(metrics['output_tokens']))}</td>"
                f"<td>{html.escape(categories)}</td>"
                "</tr>"
            )
    limits = "".join(f"<li>{html.escape(note)}</li>" for note in report["interpretation_limits"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hindsight benchmark report</title><style>
body{{font:15px/1.5 system-ui,sans-serif;color:#17212b;margin:2rem;max-width:1500px}}h1{{font-size:1.8rem}}.note{{background:#eef5fb;border-left:4px solid #3572a5;padding:.8rem 1rem}}.table-wrap{{overflow:auto;margin-top:1.5rem}}table{{border-collapse:collapse;min-width:1300px;width:100%}}caption{{text-align:left;font-weight:600;padding:.5rem 0}}th,td{{border:1px solid #d5dde5;padding:.55rem .65rem;text-align:left;vertical-align:top}}th{{background:#f3f6f8;position:sticky;top:0}}tbody tr:nth-child(even){{background:#fafbfd}}ul{{padding-left:1.25rem}}
</style></head><body><main><h1>Hindsight benchmark report</h1>
<p class="note">Offline summary of publisher-provided results. It does not rerun Hindsight or combine different operations into one score.</p>
<p>{report['models']} model variants · {html.escape(', '.join(report['operation_names']))} operations</p>
<div class="table-wrap"><table><caption>Reported result for each model variant and operation</caption>
<thead><tr><th scope="col">Row</th><th scope="col">Provider</th><th scope="col">Model</th><th scope="col">Decision model</th><th scope="col">Run date</th><th scope="col">Judge</th><th scope="col">Repeats</th><th scope="col">Operation</th><th scope="col">Passed</th><th scope="col">Pass rate</th><th scope="col">Cost (USD)</th><th scope="col">Calls</th><th scope="col">Input tokens</th><th scope="col">Output tokens</th><th scope="col">Category counts</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div><h2>Limits</h2><ul>{limits}</ul></main></body></html>"""
