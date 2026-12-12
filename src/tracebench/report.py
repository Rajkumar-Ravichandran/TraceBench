"""Deterministic JSON and standalone HTML report writers."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def write_json(report: dict[str, Any], path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def _cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return html.escape(str(value))


def write_html(report: dict[str, Any], path: str | Path) -> None:
    summary = report.get("summary", {})
    rows = []
    for case in report.get("cases", []):
        if "assertions" in case:
            for assertion in case["assertions"]:
                evidence = assertion.get("evidence", [])
                rows.append(
                    "<tr>"
                    f"<td>{_cell(case.get('id'))}</td>"
                    f"<td>{_cell(assertion.get('id'))}</td>"
                    f"<td>{_cell(assertion.get('status'))}</td>"
                    f"<td>{_cell(assertion.get('message'))}</td>"
                    f"<td><details><summary>{len(evidence)} span(s)</summary><pre>{_cell(evidence)}</pre></details></td>"
                    "</tr>"
                )
        else:
            rows.append(
                "<tr>"
                f"<td>{_cell(case.get('case_id'))}</td>"
                f"<td>comparison</td><td>{_cell(case.get('change'))}</td>"
                f"<td>Baseline and candidate case status</td>"
                f"<td><details><summary>evidence</summary><pre>{_cell(case)}</pre></details></td>"
                "</tr>"
            )
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';">
<title>TraceBench report: {_cell(report.get('suite_id'))}</title>
<style>body{{font:15px system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#172033}}h1{{margin-bottom:.3rem}}.status{{font-weight:700;color:{'#176b3a' if summary.get('status')=='pass' else '#a22929'}}}table{{border-collapse:collapse;width:100%;margin-top:1.5rem}}th,td{{border:1px solid #ccd3df;padding:.65rem;text-align:left;vertical-align:top}}th{{background:#f1f4f8}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}code{{background:#f1f4f8;padding:.1rem .25rem}}</style></head>
<body><h1>TraceBench evaluation report</h1>
<p>Suite: <code>{_cell(report.get('suite_id'))}</code></p>
<p class="status">Status: {_cell(summary.get('status','unknown'))}</p>
<p>Summary: {_cell(summary)}</p>
<table><thead><tr><th>Case</th><th>Assertion</th><th>Result</th><th>Finding</th><th>Span evidence</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></body></html>
"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(document, encoding="utf-8")
