"""Deterministic JSON, JUnit XML, and standalone HTML report writers."""

from __future__ import annotations

import html
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .privacy import redact


def write_atomic(path: str | Path, content: str | bytes) -> None:
    """Replace an output only after its complete contents are written."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8") if isinstance(content, str) else content
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=target.parent, prefix=f".{target.name}.", suffix=".tmp", delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(data)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, target)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def write_json(report: dict[str, Any], path: str | Path) -> None:
    report = redact(report)
    write_atomic(path, json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


_XML_INVALID = re.compile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\ud800-\\udfff\\ufffe\\uffff]")


def _xml_safe(value: Any) -> str:
    text = str(value)
    return _XML_INVALID.sub("�", text)


def _junit_results(report: dict[str, Any]) -> list[tuple[str, str, str, dict[str, Any] | None]]:
    """Flatten score and comparison reports to one JUnit testcase per assertion."""
    flattened = []
    for case in report.get("cases", []):
        if "assertions" in case:
            if case.get("unexpected"):
                flattened.append((case.get("id", "unknown"), "unexpected-case", "fail", {
                    "message": "trace case is absent from the evaluation suite",
                }))
            else:
                flattened.extend(
                    (case.get("id", "unknown"), item.get("id") or item.get("type", "assertion"),
                     item.get("status", "not_evaluable"), item)
                    for item in case.get("assertions", [])
                )
            continue

        case_id = case.get("case_id", "unknown")
        candidate = case.get("candidate")
        baseline = case.get("baseline")
        if candidate is None:
            prior = baseline.get("assertions", []) if isinstance(baseline, dict) else []
            if prior:
                flattened.extend((case_id, item.get("id") or item.get("type", "assertion"), "fail", {
                    "message": "case is missing from the candidate trace export",
                    "baseline": item,
                }) for item in prior)
            else:
                flattened.append((case_id, "missing-case", "fail", {
                    "message": "case is missing from the candidate trace export",
                }))
        elif candidate.get("unexpected"):
            flattened.append((case_id, "unexpected-case", "fail", {
                "message": "trace case is absent from the evaluation suite",
            }))
        elif candidate.get("assertions"):
            flattened.extend(
                (case_id, item.get("id") or item.get("type", "assertion"),
                 item.get("status", "not_evaluable"), item)
                for item in candidate["assertions"]
            )
        else:
            flattened.append((case_id, "case-result", "fail", {
                "message": f"case comparison status: {case.get('change', 'unknown')}",
            }))
    return flattened


def write_junit(report: dict[str, Any], path: str | Path) -> None:
    """Write a deterministic JUnit XML report; not-evaluable results fail closed."""
    report = redact(report)
    suite_id = _xml_safe(report.get("suite_id", "tracebench"))
    results = _junit_results(report)
    failures = sum(status != "pass" for _, _, status, _ in results)
    root = ET.Element("testsuites", {
        "name": "TraceBench",
        "tests": str(len(results)),
        "failures": str(failures),
        "errors": "0",
        "skipped": "0",
    })
    suite = ET.SubElement(root, "testsuite", {
        "name": suite_id,
        "tests": str(len(results)),
        "failures": str(failures),
        "errors": "0",
        "skipped": "0",
    })
    for case_id, assertion_id, status, details in results:
        testcase = ET.SubElement(suite, "testcase", {
            "classname": _xml_safe(f"{suite_id}.{case_id}"),
            "name": _xml_safe(assertion_id),
            "time": "0",
        })
        if status != "pass":
            message = details.get("message", "result was not evaluable") if details else "result was not evaluable"
            failure = ET.SubElement(testcase, "failure", {
                "type": "AssertionFailure" if status == "fail" else "NotEvaluable",
                "message": _xml_safe(message),
            })
            failure.text = _xml_safe(json.dumps(details, sort_keys=True, ensure_ascii=False)) if details else _xml_safe(message)

    write_atomic(path, ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n")


def _cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return html.escape(str(value))


def _evidence(value: Any) -> str:
    """Format and escape structured evidence so it wraps into readable lines."""
    return html.escape(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False))


def _summary_fields(summary: dict[str, Any]) -> list[tuple[str, str]]:
    """Return concise, human-readable summary metrics for either report shape."""
    if "baseline_pass_rate" in summary or "candidate_pass_rate" in summary:
        fields = [
            ("Baseline pass rate", summary.get("baseline_pass_rate")),
            ("Candidate pass rate", summary.get("candidate_pass_rate")),
            ("Regressed", summary.get("regressed")),
            ("Improved", summary.get("improved")),
            ("Changed", summary.get("changed")),
            ("Unchanged", summary.get("unchanged")),
            ("Added", summary.get("added")),
            ("Missing", summary.get("missing")),
        ]
        usage = summary.get("input_usage")
        if isinstance(usage, dict):
            fields.extend([
                ("Input tokens · baseline", usage.get("baseline_total")),
                ("Input tokens · candidate", usage.get("candidate_total")),
                ("Input token change", usage.get("candidate_delta")),
                ("Invalid usage cases", usage.get("invalid_cases")),
                ("Input token reduction", usage.get("reduction_percent")),
                ("Input usage cases compared", f"{usage.get('paired_cases', 0)} / {usage.get('eligible_cases', 0)}"),
            ])
        usage = summary.get("output_usage")
        if isinstance(usage, dict):
            fields.extend([
                ("Output tokens · baseline", usage.get("baseline_total")),
                ("Output tokens · candidate", usage.get("candidate_total")),
                ("Output token change", usage.get("candidate_delta")),
                ("Invalid output usage cases", usage.get("invalid_cases")),
                ("Output token reduction", usage.get("reduction_percent")),
                ("Output usage cases compared", f"{usage.get('paired_cases', 0)} / {usage.get('eligible_cases', 0)}"),
            ])
        bootstrap = summary.get("paired_case_bootstrap")
        if isinstance(bootstrap, dict):
            fields.append(("Paired evaluable cases", bootstrap.get("paired_cases", 0)))
            delta = bootstrap.get("candidate_minus_baseline")
            lower = bootstrap.get("interval_lower")
            upper = bootstrap.get("interval_upper")
            if all(isinstance(value, (int, float)) for value in (delta, lower, upper)):
                fields.extend([
                    ("Paired case pass-rate change", delta),
                    ("95% paired case interval", f"{lower:.1%} to {upper:.1%}"),
                ])
            else:
                fields.append(("Paired case interval", bootstrap.get("unavailable_reason", "Not available")))
    else:
        fields = [
            ("Assertions", summary.get("assertions")),
            ("Passed", summary.get("passed")),
            ("Failed", summary.get("failed")),
            ("Not evaluable", summary.get("not_evaluable")),
            ("Pass rate", summary.get("pass_rate")),
            ("Extra cases", summary.get("extra_cases")),
        ]

    rendered = []
    for label, value in fields:
        if value is None:
            continue
        if "reduction" in label.lower() and isinstance(value, (float, int)):
            display = f"{value:.2f}%"
        else:
            display = f"{value:.0%}" if "rate" in label.lower() and isinstance(value, (float, int)) else str(value)
        rendered.append((label, display))
    return rendered


def write_html(report: dict[str, Any], path: str | Path) -> None:
    report = redact(report)
    summary = report.get("summary", {})
    summary_cards = "".join(
        f'<div class="metric"><span>{_cell(label)}</span><strong>{_cell(value)}</strong></div>'
        for label, value in _summary_fields(summary)
    )
    dimension_tables = []
    dimensions = summary.get("dimensions", {})
    if isinstance(dimensions, dict):
        for dimension, details in sorted(dimensions.items()):
            groups = details.get("groups", {}) if isinstance(details, dict) else {}
            dimension_rows = "".join(
                "<tr>" + "".join(
                    f"<td>{_cell(value)}</td>" for value in (
                        group, metrics.get("cases"), metrics.get("assertions"),
                        metrics.get("passed"), metrics.get("failed"),
                        metrics.get("not_evaluable"),
                        f'{metrics.get("pass_rate", 0):.1%}'
                        if isinstance(metrics.get("pass_rate"), (int, float)) else "—",
                    )
                ) + "</tr>"
                for group, metrics in sorted(groups.items())
                if isinstance(metrics, dict)
            )
            dimension_tables.append(
                f'<section aria-label="Results by {_cell(dimension)}"><h2>Results by {_cell(dimension)}</h2>'
                f'<p>Unlabelled cases: {_cell(details.get("unlabelled_cases", 0))}</p>'
                '<table class="dimension-table"><thead><tr>'
                '<th scope="col">Group</th><th scope="col">Cases</th><th scope="col">Assertions</th>'
                '<th scope="col">Passed</th><th scope="col">Failed</th>'
                '<th scope="col">Not evaluable</th><th scope="col">Pass rate</th>'
                f'</tr></thead><tbody>{dimension_rows}</tbody></table></section>'
            )
    rows = []

    def row(cells: list[tuple[str, str]]) -> str:
        return "<tr>" + "".join(
            f'<td data-label="{_cell(label)}">{content}</td>' for label, content in cells
        ) + "</tr>"

    for case in report.get("cases", []):
        if "assertion_changes" in case:
            if not case["assertion_changes"]:
                rows.append(row([
                    ("Case", _cell(case.get("case_id"))),
                    ("Assertion", "case coverage"),
                    ("Result", _cell(case.get("change"))),
                    ("Finding", "No assertion results were recorded for this case."),
                    ("Span evidence", "Not included in this report diff."),
                ]))
            for change in case["assertion_changes"]:
                before = change.get("baseline_status") or "—"
                after = change.get("candidate_status") or "—"
                rows.append(row([
                    ("Case", _cell(case.get("case_id"))),
                    ("Assertion", _cell(change.get("assertion_id"))),
                    ("Result", _cell(change.get("change"))),
                    ("Finding", _cell(f"{before} → {after}")),
                    ("Span evidence", "Not included in this report diff."),
                ]))
            continue
        if "assertions" in case:
            if case.get("unexpected"):
                rows.append(row([
                    ("Case", _cell(case.get("id"))),
                    ("Assertion", "unexpected-case"),
                    ("Result", "fail"),
                    ("Finding", "trace case is absent from the evaluation suite"),
                    ("Span evidence", "—"),
                ]))
                continue
            for assertion in case["assertions"]:
                evidence = assertion.get("evidence", [])
                rows.append(row([
                    ("Case", _cell(case.get("id"))),
                    ("Assertion", _cell(assertion.get("id"))),
                    ("Result", _cell(assertion.get("status"))),
                    ("Finding", _cell(assertion.get("message"))),
                    (
                        "Span evidence",
                        f'<details><summary>{len(evidence)} span(s)</summary><pre tabindex="0">{_evidence(evidence)}</pre></details>',
                    ),
                ]))
        else:
            case_id = case.get("case_id")
            change = case.get("change", "unknown")
            baseline = case.get("baseline") or {}
            candidate = case.get("candidate") or {}
            evidence = _evidence(case)
            if change in {"added", "missing"}:
                description = "case appears only in the candidate" if change == "added" else "case is absent from the candidate"
                rows.append(row([
                    ("Case", _cell(case_id)),
                    ("Assertion", "case coverage"),
                    ("Result", _cell(change)),
                    ("Finding", _cell(description)),
                    ("Span evidence", f'<details><summary>trace details</summary><pre tabindex="0">{evidence}</pre></details>'),
                ]))
                continue

            before = {item.get("id") or item.get("type", "assertion"): item for item in baseline.get("assertions", [])}
            after = {item.get("id") or item.get("type", "assertion"): item for item in candidate.get("assertions", [])}
            assertion_ids = sorted(set(before) | set(after))
            if not assertion_ids:
                assertion_ids = ["case result"]
            for assertion_id in assertion_ids:
                before_result = before.get(assertion_id)
                after_result = after.get(assertion_id)
                assertion_evidence = _evidence({
                    "baseline": before_result,
                    "candidate": after_result,
                })
                if after_result is None:
                    result = "missing"
                    finding = "assertion is absent from the candidate"
                elif before_result is None:
                    result = after_result.get("status", "unknown")
                    finding = after_result.get("message", "assertion added in candidate")
                else:
                    result = after_result.get("status", "unknown")
                    finding = after_result.get("message", "assertion result in candidate")
                if result == "pass" and before_result and before_result.get("status") != "pass":
                    finding = f"Improved. {finding}"
                elif result != "pass" and before_result and before_result.get("status") == "pass":
                    finding = f"Regressed. {finding}"
                rows.append(row([
                    ("Case", _cell(case_id)),
                    ("Assertion", _cell(assertion_id)),
                    ("Result", _cell(result)),
                    ("Finding", _cell(finding)),
                    ("Span evidence", f'<details><summary>assertion details</summary><pre tabindex="0">{assertion_evidence}</pre></details>'),
                ]))
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';">
<title>TraceBench report: {_cell(report.get('suite_id'))}</title>
<style>
*{{box-sizing:border-box}}
.sr-only{{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}}
body{{font:15px/1.5 system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#172033}}
h1{{margin-bottom:.3rem}}
.status{{display:inline-block;margin:.5rem 0;padding:.25rem .65rem;border-radius:999px;font-weight:700;background:{'#e8f5ed' if summary.get('status')=='pass' else '#fcebea'};color:{'#176b3a' if summary.get('status')=='pass' else '#a22929'}}}
.summary{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(8rem,100%),1fr));gap:.65rem;margin:1rem 0}}
.metric{{display:grid;gap:.2rem;padding:.7rem;border:1px solid #d9dee8;border-radius:.6rem;background:#f8fafc}}
.metric span{{font-size:.82rem;color:#566176}}.metric strong{{font-size:1.25rem;font-variant-numeric:tabular-nums}}
table{{border-collapse:collapse;width:100%;margin-top:1.5rem;table-layout:fixed}}
.dimension-table{{margin-top:.5rem}}
th,td{{border:1px solid #ccd3df;padding:.65rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}}
th{{background:#f1f4f8}}
pre{{max-height:20rem;max-width:100%;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.45 ui-monospace,monospace}}
pre:focus-visible{{outline:2px solid #176b3a;outline-offset:2px}}
code{{background:#f1f4f8;padding:.1rem .25rem;overflow-wrap:anywhere}}
@media(max-width:640px){{
  .report-table,.report-table tbody,.report-table tr,.report-table td{{display:block;width:100%}}
  .report-table thead{{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}}
  .report-table tr{{margin:1rem 0;border:1px solid #ccd3df;border-radius:.6rem;overflow:hidden;background:white}}
  .report-table td{{display:grid;grid-template-columns:minmax(6.75rem,35%) minmax(0,1fr);gap:.5rem;border:0;border-bottom:1px solid #e5e9f0;padding:.6rem}}
  .report-table td::before{{content:attr(data-label);font-weight:650;color:#41506a}}
  .report-table td:last-child{{display:block}}
  .report-table td:last-child::before{{display:block;margin-bottom:.35rem}}
  .report-table td:last-child{{border-bottom:0}}
  .report-table details,.report-table pre{{min-width:0;max-width:100%}}
  .report-table td:last-child pre{{max-height:min(60vh,20rem);overflow:auto}}
}}
</style></head>
<body><main>
<h1>TraceBench evaluation report</h1>
<p>Suite: <code>{_cell(report.get('suite_id'))}</code></p>
<p class="status" aria-label="Report status">Status: {_cell(summary.get('status','unknown'))}</p>
<section class="summary" aria-label="Evaluation summary">{summary_cards}</section>
{''.join(dimension_tables)}
<table class="report-table"><caption class="sr-only">Assertion results and supporting trace evidence</caption><thead><tr><th scope="col">Case</th><th scope="col">Assertion</th><th scope="col">Result</th><th scope="col">Finding</th><th scope="col">Span evidence</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
</main></body></html>
"""
    write_atomic(path, document)
