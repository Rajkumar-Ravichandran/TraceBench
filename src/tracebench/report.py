"""Deterministic JSON, JUnit XML, and standalone HTML report writers."""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .privacy import redact


def write_json(report: dict[str, Any], path: str | Path) -> None:
    report = redact(report)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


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

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n")


def _cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return html.escape(str(value))


def write_html(report: dict[str, Any], path: str | Path) -> None:
    report = redact(report)
    summary = report.get("summary", {})
    rows = []
    for case in report.get("cases", []):
        if "assertions" in case:
            if case.get("unexpected"):
                rows.append(
                    "<tr>"
                    f"<td>{_cell(case.get('id'))}</td>"
                    "<td>unexpected-case</td><td>fail</td>"
                    "<td>trace case is absent from the evaluation suite</td>"
                    "<td>—</td></tr>"
                )
                continue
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
