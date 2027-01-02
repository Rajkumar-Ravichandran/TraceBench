"""Compare deterministic source-review scores across ordered checkpoints."""

from __future__ import annotations

import html
import json
from pathlib import Path, PurePosixPath
from typing import Any

from .errors import InputError
from .review_benchmark import (
    _read_json,
    _text,
    evaluate_review_benchmark,
    load_review_benchmark,
    load_review_results,
)

MAX_CHECKPOINTS = 25


def _subset_recall(runs: list[dict[str, Any]], defect_ids: set[str]) -> float | None:
    if not defect_ids:
        return None
    return sum(
        len(set(run["detected_defect_ids"]) & defect_ids) / len(defect_ids)
        for run in runs
    ) / len(runs)


def _input_path(root: Path, value: Any, field: str) -> Path:
    text = _text(value, field)
    relative = PurePosixPath(text)
    if relative.is_absolute() or ".." in relative.parts or "\\" in text:
        raise InputError(f"{field} must be a safe path below the trajectory manifest")
    candidate = root.joinpath(*relative.parts)
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise InputError(
            f"{field} must resolve to a file below the trajectory manifest"
        ) from exc
    if not resolved.is_file():
        raise InputError(f"{field} must resolve to a regular file")
    return resolved


def load_review_trajectory(path: str | Path) -> dict[str, Any]:
    """Load and score a manifest of ordered review checkpoints."""
    manifest_path = Path(path)
    value = _read_json(manifest_path, "review trajectory")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("review trajectory schema_version must be 1")
    trajectory_id = _text(value.get("id"), "review trajectory id")
    checkpoints = value.get("checkpoints")
    if (
        not isinstance(checkpoints, list)
        or not 2 <= len(checkpoints) <= MAX_CHECKPOINTS
    ):
        raise InputError(
            f"review trajectory checkpoints must contain 2 to {MAX_CHECKPOINTS} items"
        )

    root = manifest_path.resolve(strict=True).parent
    checkpoint_ids: set[str] = set()
    normalized_checkpoints = []
    for index, item in enumerate(checkpoints, 1):
        field = f"review checkpoint {index}"
        if not isinstance(item, dict):
            raise InputError(f"{field} must be an object")
        checkpoint_id = _text(item.get("id"), f"{field} id")
        if checkpoint_id in checkpoint_ids:
            raise InputError(f"duplicate review checkpoint id {checkpoint_id!r}")
        checkpoint_ids.add(checkpoint_id)
        normalized_checkpoints.append((checkpoint_id, item))

    scored: list[dict[str, Any]] = []
    previous_defects: set[str] = set()
    for index, (checkpoint_id, item) in enumerate(normalized_checkpoints, 1):
        field = f"review checkpoint {index}"
        benchmark_path = _input_path(root, item.get("benchmark"), f"{field} benchmark")
        results_path = _input_path(root, item.get("results"), f"{field} results")
        benchmark = load_review_benchmark(benchmark_path)
        results = load_review_results(results_path, benchmark)
        report = evaluate_review_benchmark(benchmark, results)
        defect_ids = {defect["id"] for defect in benchmark["defects"]}
        new_ids = defect_ids - previous_defects
        persistent_ids = defect_ids & previous_defects
        run_groups: dict[str, list[dict[str, Any]]] = {}
        for run in report["runs"]:
            run_groups.setdefault(run["reviewer"], []).append(run)
        reviewer_rows = []
        for reviewer in sorted(run_groups, key=lambda text: (text.casefold(), text)):
            runs = run_groups[reviewer]
            summary = next(
                row for row in report["reviewers"] if row["reviewer"] == reviewer
            )
            reviewer_rows.append(
                {
                    "reviewer": reviewer,
                    "run_count": len(runs),
                    "mean": summary["mean"],
                    "stability": summary["stability"],
                    "precision": summary["mean"]["precision"],
                    "f1": summary["mean"]["f1"],
                    "new_defect_count": len(new_ids) if scored else None,
                    "new_defect_recall": _subset_recall(runs, new_ids)
                    if scored
                    else None,
                    "persistent_defect_count": len(persistent_ids) if scored else None,
                    "persistent_defect_recall": _subset_recall(runs, persistent_ids)
                    if scored
                    else None,
                }
            )
        scored.append(
            {
                "checkpoint_id": checkpoint_id,
                "benchmark_id": benchmark["id"],
                "defect_count": len(defect_ids),
                "new_defect_count": len(new_ids) if scored else None,
                "persistent_defect_count": len(persistent_ids) if scored else None,
                "resolved_defect_count": len(previous_defects - defect_ids)
                if scored
                else None,
                "reviewers": reviewer_rows,
            }
        )
        previous_defects = defect_ids

    return {
        "trajectory_id": trajectory_id,
        "scope": (
            "Deterministic review scores across supplied checkpoints. Defect IDs are treated as "
            "stable identities across adjacent checkpoints. This does not measure code erosion "
            "or general review quality."
        ),
        "checkpoints": scored,
    }


def render_review_trajectory_html(report: dict[str, Any]) -> str:
    """Render a standalone table with checkpoint review metrics."""
    escape = lambda value: html.escape(str(value), quote=True)
    rows = []
    for checkpoint in report["checkpoints"]:
        for reviewer in checkpoint["reviewers"]:
            mean = reviewer["mean"]

            def metric(value: Any) -> str:
                return "Not available" if value is None else f"{value:.1%}"

            rows.append(
                "<tr>"
                f'<th scope="row">{escape(checkpoint["checkpoint_id"])}</th>'
                f"<td>{escape(reviewer['reviewer'])}</td>"
                f"<td>{metric(mean['precision'])}</td>"
                f"<td>{metric(mean['recall'])}</td>"
                f"<td>{metric(mean['f1'])}</td>"
                f"<td>{metric(reviewer['new_defect_recall'])}</td>"
                f"<td>{metric(reviewer['persistent_defect_recall'])}</td>"
                f"<td>{reviewer['run_count']}</td></tr>"
            )
    safe_scope = (
        json.dumps(report["scope"])
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    return (
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Review trajectory</title><style>
body{font:16px/1.5 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#17212b;margin:2rem auto;padding:0 1rem;max-width:68rem}
h1{font-size:1.7rem}p{color:#465568;max-width:75ch}.table-wrap{overflow-x:auto;border:1px solid #cbd5df;border-radius:.5rem}
table{border-collapse:collapse;width:100%;min-width:42rem}th,td{text-align:left;padding:.7rem .8rem;border-bottom:1px solid #dce3ea;font-variant-numeric:tabular-nums}
thead{background:#f1f5f9}tbody tr:last-child th,tbody tr:last-child td{border-bottom:0}
</style></head><body><main><h1>Review trajectory</h1><p id="scope"></p><div class="table-wrap"><table>
<thead><tr><th>Checkpoint</th><th>Reviewer</th><th>Overall precision</th><th>Overall recall</th><th>Overall F1</th><th>New defect recall</th><th>Persistent defect recall</th><th>Runs</th></tr></thead>
<tbody>"""
        + "".join(rows)
        + (
            "</tbody></table></div><script>document.getElementById('scope').textContent="
            f"{safe_scope};</script></main></body></html>"
        )
    )
