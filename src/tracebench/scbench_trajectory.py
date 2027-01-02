"""Read SlopCodeBench checkpoint results as a bounded local trajectory report."""

from __future__ import annotations

import html
import json
import math
import re
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import check_json_nesting, reject_duplicate_keys
from .otel import MAX_INPUT_BYTES

_MAX_ROWS = 2_000
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")


def _identifier(value: Any, label: str) -> str:
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise InputError(f"SlopCodeBench {label} must be a short identifier")
    return value


def _number(value: Any, label: str, *, maximum: float | None = None) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InputError(f"SlopCodeBench {label} must be numeric, or null")
    try:
        number = float(value)
    except OverflowError as exc:
        raise InputError(f"SlopCodeBench {label} must be finite, or null") from exc
    if (
        not math.isfinite(number)
        or number < 0
        or (maximum is not None and number > maximum)
    ):
        limit = (
            f" between 0 and {maximum}"
            if maximum is not None
            else " non-negative and finite"
        )
        raise InputError(f"SlopCodeBench {label} must be{limit}, or null")
    return number


def _count(value: Any, label: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise InputError(
            f"SlopCodeBench {label} must be a non-negative integer, or null"
        )
    return value


def load_scbench_trajectory(path: str | Path) -> dict[str, Any]:
    """Load checkpoint_results.jsonl and report per-problem changes.

    Code-quality deltas are available only for adjacent checkpoints measured by the
    same scb-check version. Correctness and regression-test rates do not use that gate.
    """
    source = Path(path)
    try:
        if source.stat().st_size > MAX_INPUT_BYTES:
            raise InputError(
                f"SlopCodeBench checkpoint results exceed the {MAX_INPUT_BYTES}-byte input limit"
            )
        with source.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(
                f"SlopCodeBench checkpoint results exceed the {MAX_INPUT_BYTES}-byte input limit"
            )
        text = raw.decode("utf-8")
    except InputError:
        raise
    except (OSError, UnicodeError) as exc:
        raise InputError(
            f"cannot read SlopCodeBench checkpoint results {source}: {exc}"
        ) from exc

    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            check_json_nesting(line)
            value = json.loads(line, object_pairs_hook=reject_duplicate_keys)
        except (ValueError, RecursionError) as exc:
            raise InputError(
                f"invalid SlopCodeBench JSON on line {line_number}: {exc}"
            ) from exc
        if not isinstance(value, dict):
            raise InputError(f"SlopCodeBench line {line_number} must contain an object")
        if len(rows) >= _MAX_ROWS:
            raise InputError(
                f"SlopCodeBench results cannot contain more than {_MAX_ROWS} rows"
            )

        required_fields = (
            "problem",
            "version",
            "checkpoint",
            "idx",
            "state",
            "strict_pass_rate",
            "core_pass_rate",
            "regression_total",
            "regression_passed",
        )
        missing_fields = [field for field in required_fields if field not in value]
        if missing_fields:
            raise InputError(
                f"SlopCodeBench line {line_number} is missing required fields: "
                + ", ".join(missing_fields)
            )
        problem = _identifier(value.get("problem"), f"line {line_number} problem")
        problem_version = value.get("version")
        if type(problem_version) is not int or problem_version < 1:
            raise InputError(
                f"SlopCodeBench line {line_number} version must be a positive problem version"
            )
        checkpoint = _identifier(
            value.get("checkpoint"), f"line {line_number} checkpoint"
        )
        index = value.get("idx")
        if type(index) is not int or index < 1:
            raise InputError(
                f"SlopCodeBench line {line_number} idx must be a positive integer"
            )
        state = _identifier(value.get("state"), f"line {line_number} state")

        normalized: dict[str, Any] = {
            "problem": problem,
            "problem_version": problem_version,
            "checkpoint": checkpoint,
            "idx": index,
            "state": state,
            "strict_pass_rate": _number(
                value.get("strict_pass_rate"),
                f"line {line_number} strict_pass_rate",
                maximum=1,
            ),
            "core_pass_rate": _number(
                value.get("core_pass_rate"),
                f"line {line_number} core_pass_rate",
                maximum=1,
            ),
            "regression_total": _count(
                value.get("regression_total"), f"line {line_number} regression_total"
            ),
            "regression_passed": _count(
                value.get("regression_passed"), f"line {line_number} regression_passed"
            ),
            "verbosity": _number(
                value.get("verbosity"), f"line {line_number} verbosity", maximum=1
            ),
            "erosion": _number(
                value.get("erosion"), f"line {line_number} erosion", maximum=1
            ),
            "cc_max": _count(value.get("cc_max"), f"line {line_number} cc_max"),
            "cost": _number(value.get("cost"), f"line {line_number} cost"),
            "duration": _number(value.get("duration"), f"line {line_number} duration"),
            "steps": _count(value.get("steps"), f"line {line_number} steps"),
            "scb_check_version": value.get("scb_check_version"),
        }
        if (
            normalized["regression_total"] is not None
            and normalized["regression_passed"] is not None
            and normalized["regression_passed"] > normalized["regression_total"]
        ):
            raise InputError(
                f"SlopCodeBench line {line_number} regression_passed cannot exceed regression_total"
            )
        version = normalized["scb_check_version"]
        if version is not None and (
            not isinstance(version, str)
            or not 1 <= len(version) <= 40
            or not version.isprintable()
        ):
            raise InputError(
                f"SlopCodeBench line {line_number} scb_check_version must be a short printable string, or null"
            )
        normalized["regression_pass_rate"] = (
            normalized["regression_passed"] / normalized["regression_total"]
            if normalized["regression_total"] not in (None, 0)
            and normalized["regression_passed"] is not None
            else None
        )
        rows.append(normalized)

    if not rows:
        raise InputError(
            "SlopCodeBench checkpoint results must contain at least one row"
        )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(row["problem"], []).append(row)

    problems = []
    for problem in sorted(grouped):
        ordered = sorted(grouped[problem], key=lambda row: row["idx"])
        problem_versions = {row["problem_version"] for row in ordered}
        if len(problem_versions) != 1:
            raise InputError(
                f"SlopCodeBench problem {problem!r} mixes problem versions"
            )
        indices = [row["idx"] for row in ordered]
        checkpoint_ids = [row["checkpoint"] for row in ordered]
        if len(indices) != len(set(indices)):
            raise InputError(
                f"SlopCodeBench problem {problem!r} has duplicate checkpoint indices"
            )
        if len(checkpoint_ids) != len(set(checkpoint_ids)):
            raise InputError(
                f"SlopCodeBench problem {problem!r} has duplicate checkpoint IDs"
            )

        checkpoints = []
        previous = None
        for row in ordered:
            quality_status = "first_checkpoint"
            quality_detail = "No prior checkpoint"
            quality_delta = None
            quality_delta_unavailable = {}
            outcome_status = "first_checkpoint"
            outcome_detail = "No prior checkpoint"
            outcome_delta = None
            outcome_delta_unavailable = {}
            if previous is not None:
                if row["idx"] != previous["idx"] + 1:
                    quality_status = "checkpoint_gap"
                    quality_detail = "Not compared: checkpoint index gap"
                    outcome_status = "checkpoint_gap"
                    outcome_detail = "Not compared: checkpoint index gap"
                elif row["state"] != "ran":
                    quality_status = "current_checkpoint_not_ran"
                    quality_detail = (
                        f"Not compared: current checkpoint state is {row['state']}"
                    )
                    outcome_status = "current_checkpoint_not_ran"
                    outcome_detail = (
                        f"Not compared: current checkpoint state is {row['state']}"
                    )
                elif previous["state"] != "ran":
                    quality_status = "previous_checkpoint_not_ran"
                    quality_detail = f"Not compared: previous checkpoint state is {previous['state']}"
                    outcome_status = "previous_checkpoint_not_ran"
                    outcome_detail = f"Not compared: previous checkpoint state is {previous['state']}"
                elif (
                    row["scb_check_version"] is None
                    or previous["scb_check_version"] is None
                ):
                    quality_status = "missing_scb_check_version"
                    missing = []
                    if previous["scb_check_version"] is None:
                        missing.append("previous")
                    if row["scb_check_version"] is None:
                        missing.append("current")
                    quality_detail = (
                        "Not compared: missing scb-check version for "
                        + " and ".join(missing)
                    )
                    outcome_status = "adjacent"
                    outcome_detail = "Compared with previous checkpoint"
                elif row["scb_check_version"] != previous["scb_check_version"]:
                    quality_status = "scb_check_version_changed"
                    quality_detail = (
                        "Not compared: scb-check version changed from "
                        f"{previous['scb_check_version']} to {row['scb_check_version']}"
                    )
                    outcome_status = "adjacent"
                    outcome_detail = "Compared with previous checkpoint"
                else:
                    quality_status = "comparable"
                    quality_detail = (
                        f"Compared with scb-check {row['scb_check_version']}"
                    )
                    outcome_status = "adjacent"
                    outcome_detail = "Compared with previous checkpoint"
                    metrics = ("verbosity", "erosion", "cc_max")
                    quality_delta = {
                        key: (
                            row[key] - previous[key]
                            if row[key] is not None and previous[key] is not None
                            else None
                        )
                        for key in metrics
                    }
                if (
                    row["idx"] == previous["idx"] + 1
                    and row["state"] == "ran"
                    and previous["state"] == "ran"
                ):
                    outcome_delta = {
                        key: (
                            row[key] - previous[key]
                            if row[key] is not None and previous[key] is not None
                            else None
                        )
                        for key in (
                            "strict_pass_rate",
                            "core_pass_rate",
                            "regression_pass_rate",
                        )
                    }
                    for key, label in (
                        ("strict_pass_rate", "Strict pass rate"),
                        ("core_pass_rate", "Core pass rate"),
                    ):
                        if outcome_delta[key] is None:
                            missing = [
                                checkpoint_label
                                for checkpoint_label, checkpoint in (
                                    ("previous", previous),
                                    ("current", row),
                                )
                                if checkpoint[key] is None
                            ]
                            outcome_delta_unavailable[key] = (
                                f"{label} not measured at "
                                + " and ".join(missing)
                                + " checkpoint"
                            )
                    if outcome_delta["regression_pass_rate"] is None:
                        reasons = []
                        for checkpoint_label, checkpoint in (
                            ("previous", previous),
                            ("current", row),
                        ):
                            if checkpoint["regression_total"] == 0:
                                reasons.append(
                                    f"no regression tests at {checkpoint_label} checkpoint"
                                )
                            elif (
                                checkpoint["regression_total"] is None
                                or checkpoint["regression_passed"] is None
                            ):
                                reasons.append(
                                    f"regression counts missing at {checkpoint_label} checkpoint"
                                )
                        outcome_delta_unavailable["regression_pass_rate"] = (
                            "; ".join(reasons) or "regression pass rate not measured"
                        )
            if quality_status == "comparable" and quality_delta is not None:
                for key in ("verbosity", "erosion", "cc_max"):
                    if quality_delta[key] is None:
                        label = (
                            "maximum cyclomatic complexity" if key == "cc_max" else key
                        )
                        missing = [
                            checkpoint_label
                            for checkpoint_label, checkpoint in (
                                ("previous", previous),
                                ("current", row),
                            )
                            if checkpoint[key] is None
                        ]
                        quality_delta_unavailable[key] = (
                            f"{label} not measured at "
                            + " and ".join(missing)
                            + " checkpoint"
                        )
            checkpoints.append(
                {
                    **row,
                    "quality_comparison_status": quality_status,
                    "quality_comparison_detail": quality_detail,
                    "quality_delta_from_previous": quality_delta,
                    "quality_delta_unavailable": quality_delta_unavailable,
                    "outcome_comparison_status": outcome_status,
                    "outcome_comparison_detail": outcome_detail,
                    "outcome_delta_from_previous": outcome_delta,
                    "outcome_delta_unavailable": outcome_delta_unavailable,
                }
            )
            previous = row
        problems.append(
            {
                "problem": problem,
                "checkpoint_count": len(checkpoints),
                "checkpoints": checkpoints,
            }
        )

    return {
        "schema_version": 1,
        "source_format": "SlopCodeBench checkpoint_results.jsonl",
        "scope": (
            "Per-problem checkpoint measurements from the supplied run. Correctness, cost, and "
            "code-quality fields are descriptive. Code-quality deltas are shown only for adjacent "
            "checkpoints with the same scb-check version. The report does not run an agent, "
            "validate benchmark tests, or establish general code quality."
        ),
        "row_count": len(rows),
        "problems": problems,
    }


def render_scbench_trajectory_html(report: dict[str, Any]) -> str:
    """Render a standalone, escaped table of checkpoint measurements."""
    e = lambda value: html.escape(str(value), quote=True)

    def rate(value: Any) -> str:
        return "Not measured" if value is None else f"{value:.1%}"

    def number(value: Any, digits: int = 3) -> str:
        if value is None:
            return "Not measured"
        if digits == 0 and type(value) is int:
            return str(value)
        return f"{value:.{digits}f}"

    def delta_rate(
        value: Any, status: str, detail: str, unavailable: str | None
    ) -> str:
        if value is not None:
            return f"{value * 100:+.1f} pp"
        if status == "adjacent":
            return unavailable or "Not measured"
        return detail

    def delta_number(value: Any, status: str, unavailable: str | None) -> str:
        if value is not None:
            return f"{value:+.3f}"
        if status == "comparable":
            return unavailable or "Not measured"
        return "Not comparable"

    def delta_count(value: Any, status: str, unavailable: str | None) -> str:
        if value is not None:
            return f"{value:+d}"
        if status == "comparable":
            return unavailable or "Not measured"
        return "Not comparable"

    problem_count = len(report["problems"])
    problem_label = "problem" if problem_count == 1 else "problems"
    body = []
    for problem_index, problem in enumerate(report["problems"], start=1):
        hint_id = f"scbench-scroll-hint-{problem_index}"
        body.append(
            f"<section><h2>{e(problem['problem'])}</h2>"
            f'<p class="table-hint" id="{hint_id}">'
            "Scroll horizontally to view all 16 columns. Focus the table below and use the arrow keys to scroll.</p>"
            f'<div class="table-wrap" role="region" tabindex="0" '
            f'aria-label="Checkpoint metrics for {e(problem["problem"])}" '
            f'aria-describedby="{hint_id}">'
            "<table>"
        )
        body.append(
            "<thead><tr><th>Checkpoint</th><th>State</th><th>Strict pass</th><th>Core pass</th>"
            "<th>Strict change (pp)</th><th>Core change (pp)</th>"
            "<th>Regression pass</th><th>Regression change (pp)</th>"
            "<th>Verbosity</th><th>Verbosity Δ</th><th>Erosion</th><th>Erosion Δ</th>"
            "<th>Max CC</th><th>Max CC Δ</th>"
            "<th>scb-check version</th><th>Quality comparison</th></tr></thead><tbody>"
        )
        for row in problem["checkpoints"]:
            body.append(
                "<tr>"
                f'<th scope="row">{e(row["checkpoint"])}</th>'
                f"<td>{e(row['state'])}</td>"
                f"<td>{rate(row['strict_pass_rate'])}</td>"
                f"<td>{rate(row['core_pass_rate'])}</td>"
                f"<td>{delta_rate((row['outcome_delta_from_previous'] or {}).get('strict_pass_rate'), row['outcome_comparison_status'], row['outcome_comparison_detail'], (row['outcome_delta_unavailable'] or {}).get('strict_pass_rate'))}</td>"
                f"<td>{delta_rate((row['outcome_delta_from_previous'] or {}).get('core_pass_rate'), row['outcome_comparison_status'], row['outcome_comparison_detail'], (row['outcome_delta_unavailable'] or {}).get('core_pass_rate'))}</td>"
                f"<td>{rate(row['regression_pass_rate'])}</td>"
                f"<td>{delta_rate((row['outcome_delta_from_previous'] or {}).get('regression_pass_rate'), row['outcome_comparison_status'], row['outcome_comparison_detail'], (row['outcome_delta_unavailable'] or {}).get('regression_pass_rate'))}</td>"
                f"<td>{number(row['verbosity'])}</td>"
                f"<td>{delta_number((row['quality_delta_from_previous'] or {}).get('verbosity'), row['quality_comparison_status'], (row['quality_delta_unavailable'] or {}).get('verbosity'))}</td>"
                f"<td>{number(row['erosion'])}</td>"
                f"<td>{delta_number((row['quality_delta_from_previous'] or {}).get('erosion'), row['quality_comparison_status'], (row['quality_delta_unavailable'] or {}).get('erosion'))}</td>"
                f"<td>{number(row['cc_max'], 0)}</td>"
                f"<td>{delta_count((row['quality_delta_from_previous'] or {}).get('cc_max'), row['quality_comparison_status'], (row['quality_delta_unavailable'] or {}).get('cc_max'))}</td>"
                f"<td>{e(row['scb_check_version'] or 'Not recorded')}</td>"
                f"<td>{e(row['quality_comparison_detail'])}</td></tr>"
            )
        body.append("</tbody></table></div></section>")
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>SCBench checkpoint trajectory</title><style>"
        "body{font:16px/1.5 system-ui,-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;"
        "color:#17212b;margin:2rem auto;padding:0 1rem;max-width:86rem}"
        "h1{font-size:1.7rem}p{color:#465568;max-width:80ch}"
        ".table-wrap{overflow-x:auto;border:1px solid #cbd5df;border-radius:.5rem;margin:1rem 0 2rem}"
        ".table-wrap:focus-visible{outline:3px solid #2563eb;outline-offset:3px}"
        ".table-hint{font-size:.875rem;margin:.75rem;color:#465568;max-width:none}"
        "table{border-collapse:collapse;width:100%;min-width:55rem}"
        "th,td{text-align:left;padding:.65rem .75rem;border-bottom:1px solid #dce3ea;"
        "font-variant-numeric:tabular-nums}thead{background:#f1f5f9}"
        "thead th:first-child{position:sticky;left:0;z-index:2;background:#f1f5f9}"
        "tbody th[scope=row]{position:sticky;left:0;z-index:1;background:#fff}"
        "tbody tr:last-child th,tbody tr:last-child td{border-bottom:0}"
        "</style></head><body><main><h1>SCBench checkpoint trajectory</h1>"
        f"<p>{e(report['row_count'])} checkpoint rows across {e(problem_count)} {problem_label}.</p>"
        f"<p>{e(report['scope'])}</p>{''.join(body)}</main>"
        "<script>document.querySelectorAll('.table-wrap').forEach(region=>region.addEventListener('keydown',event=>{"
        "if(event.key!=='ArrowLeft'&&event.key!=='ArrowRight')return;"
        "event.preventDefault();region.scrollBy({left:(event.key==='ArrowRight'?1:-1)*Math.max(80,region.clientWidth*.75)});"
        "}));</script></body></html>"
    )
