"""Aggregate recurring deterministic assertion failures across comparisons."""

from __future__ import annotations

import hashlib
import html
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import DuplicateJSONKeyError, check_json_nesting, reject_duplicate_keys

_BAD_STATUSES = {"fail", "not_evaluable"}
_MAX_REPORT_BYTES = 32 * 1024 * 1024
_MAX_CASE_REFERENCES_PER_PATTERN = 25
_MAX_CASE_ID_LENGTH = 256


def _load_comparison(path: Path) -> dict[str, Any]:
    try:
        if path.stat().st_size > _MAX_REPORT_BYTES:
            raise InputError(f"comparison report is too large: {path}")
        text = path.read_text(encoding="utf-8")
        check_json_nesting(text)
        report = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        RecursionError,
        ValueError,
    ) as exc:
        raise InputError(f"cannot read comparison report {path}: {exc}") from exc
    if not isinstance(report, dict) or not isinstance(report.get("suite_id"), str):
        raise InputError(f"comparison report has no valid suite_id: {path}")
    if not isinstance(report.get("cases"), list):
        raise InputError(f"comparison report has no valid cases list: {path}")
    return report


def triage_comparisons(
    paths: list[str | Path], *, include_case_ids: bool = False
) -> dict[str, Any]:
    """Report repeated failures, with bounded case IDs only when explicitly requested."""
    if len(paths) < 2:
        raise InputError("triage needs at least two comparison reports")
    reports = [_load_comparison(Path(path)) for path in paths]
    fingerprints = {
        hashlib.sha256(json.dumps(report, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        for report in reports
    }
    if len(fingerprints) != len(reports):
        raise InputError(
            "comparison reports must contain distinct runs; duplicate reports are not "
            "evidence of recurrence"
        )
    suite_ids = {report["suite_id"] for report in reports}
    if len(suite_ids) != 1:
        raise InputError("all comparison reports must use the same suite_id")

    run_indexes: dict[tuple[str, str], set[int]] = {}
    case_occurrences: Counter[tuple[str, str]] = Counter()
    case_references: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    case_references_omitted: Counter[tuple[str, str]] = Counter()
    total_issue_cases = 0
    total_missing_candidate_cases = 0
    total_cases = 0

    for run_index, report in enumerate(reports, start=1):
        total_cases += len(report["cases"])
        case_ids: set[str] = set()
        run_keys: set[tuple[str, str]] = set()
        run_case_keys: dict[str, set[tuple[str, str]]] = defaultdict(set)
        for case in report["cases"]:
            if not isinstance(case, dict) or not isinstance(case.get("case_id"), str):
                raise InputError(f"comparison report {run_index} has an invalid case")
            case_id = case["case_id"]
            if case_id in case_ids:
                raise InputError(f"comparison report {run_index} has duplicate case IDs")
            case_ids.add(case_id)
            candidate = case.get("candidate")
            if candidate is None:
                key = ("missing_case", "fail")
                run_keys.add(key)
                run_case_keys[case_id].add(key)
                total_missing_candidate_cases += 1
                continue
            if not isinstance(candidate, dict):
                raise InputError(f"comparison report {run_index} has an invalid candidate case")
            if candidate.get("unexpected") is True:
                key = ("unexpected_case", "fail")
                run_keys.add(key)
                run_case_keys[case_id].add(key)
            assertions = candidate.get("assertions", [])
            if not isinstance(assertions, list):
                raise InputError(f"comparison report {run_index} has an invalid assertion list")
            assertion_ids: set[str] = set()
            for assertion in assertions:
                if not isinstance(assertion, dict):
                    raise InputError(f"comparison report {run_index} has an invalid assertion")
                assertion_id = assertion.get("id")
                assertion_type = assertion.get("type")
                status = assertion.get("status")
                if not all(
                    isinstance(value, str) and value
                    for value in (assertion_id, assertion_type, status)
                ):
                    raise InputError(f"comparison report {run_index} has incomplete assertion metadata")
                if assertion_id in assertion_ids:
                    raise InputError(f"comparison report {run_index} has duplicate assertion IDs in a case")
                assertion_ids.add(assertion_id)
                if status not in _BAD_STATUSES:
                    if status != "pass":
                        raise InputError(f"comparison report {run_index} has an unsupported assertion status")
                    continue
                key = (assertion_type, status)
                run_keys.add(key)
                run_case_keys[case_id].add(key)
        total_issue_cases += sum(bool(keys) for keys in run_case_keys.values())
        for key in run_keys:
            run_indexes.setdefault(key, set()).add(run_index)
        for keys in run_case_keys.values():
            for key in keys:
                case_occurrences[key] += 1
        if include_case_ids:
            for case_id, keys in run_case_keys.items():
                for key in keys:
                    references = case_references[key]
                    if len(case_id) > _MAX_CASE_ID_LENGTH:
                        case_references_omitted[key] += 1
                    elif len(references) < _MAX_CASE_REFERENCES_PER_PATTERN:
                        references.append({"run": run_index, "case_id": case_id})
                    else:
                        case_references_omitted[key] += 1

    patterns = []
    ordered_keys = sorted(
        case_occurrences,
        key=lambda key: (-case_occurrences[key], key),
    )
    for key in ordered_keys:
        assertion_type, status = key
        fingerprint = hashlib.sha256(
            json.dumps([assertion_type, status], separators=(",", ":")).encode()
        ).hexdigest()[:16]
        pattern = {
            "pattern_id": f"failure-{fingerprint}",
            "assertion_type": assertion_type,
            "status": status,
            "affected_runs": sorted(run_indexes[key]),
            "run_count": len(run_indexes[key]),
            "run_rate": len(run_indexes[key]) / len(reports),
            "case_occurrences": case_occurrences[key],
            "case_rate": case_occurrences[key] / total_cases if total_cases else 0.0,
        }
        if include_case_ids:
            pattern["case_references"] = case_references[key]
            pattern["case_references_omitted"] = case_references_omitted[key]
        patterns.append(pattern)
    return {
        "schema_version": 1,
        "suite_id": next(iter(suite_ids)),
        "run_count": len(reports),
        "case_count": total_cases,
        "candidate_issue_pattern_count": len(patterns),
        "candidate_issue_case_occurrences": total_issue_cases,
        "missing_candidate_case_occurrences": total_missing_candidate_cases,
        "case_ids_included": include_case_ids,
        "privacy": (
            "Case IDs were explicitly requested. Trace evidence, assertion IDs, and failure "
            "messages are not included. Review case IDs before sharing this report."
            if include_case_ids
            else "Aggregate counts only; no trace evidence, case IDs, assertion IDs, "
            "or failure messages are included."
        ),
        "patterns": patterns,
    }


def render_triage_html(report: dict[str, Any]) -> str:
    """Render an aggregate-only, standalone report."""
    include_case_ids = report.get("case_ids_included") is True
    reference_header = "<th>Case references</th>" if include_case_ids else ""
    rows = []
    for pattern in report["patterns"]:
        cells = [
            f"<td><code>{html.escape(pattern['pattern_id'])}</code></td>",
            f"<td>{html.escape(pattern['assertion_type'])}</td>",
            f"<td>{html.escape(pattern['status'])}</td>",
            f"<td>{pattern['run_count']} / {report['run_count']}</td>",
            f"<td>{pattern['case_occurrences']}</td>",
            f"<td>{pattern['run_rate']:.1%}</td>",
            f"<td>{pattern['case_rate']:.1%}</td>",
        ]
        if include_case_ids:
            references = ", ".join(
                f"run {reference['run']}: <code>{html.escape(reference['case_id'])}</code>"
                for reference in pattern.get("case_references", [])
            )
            omitted = pattern.get("case_references_omitted", 0)
            if omitted:
                references += f"<br>{omitted} more omitted"
            cells.append(f"<td>{references}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    rendered_rows = "".join(rows) or (
        f'<tr><td colspan="{8 if include_case_ids else 7}">No candidate failures found.</td></tr>'
    )
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>TraceBench candidate failure patterns</title>
<style>
body {{ font: 16px system-ui, sans-serif; max-width: 960px; margin: 3rem auto; padding: 0 1rem; color: #172033; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border-bottom: 1px solid #ccd3df; padding: .7rem; text-align: left; }}
th {{ background: #f3f5f8; }}
code {{ font-size: .9em; }}
.note {{ color: #46546a; }}
</style>
<h1>Candidate failure patterns across runs</h1>
<p>Suite: <code>{html.escape(report['suite_id'])}</code>. Reports: {report['run_count']}.
Cases with issues: {report['candidate_issue_case_occurrences']} of {report['case_count']}.
Run and case rates use all supplied runs and cases as their denominators.</p>
<p class="note">Patterns group by assertion type and status. They combine assertions with the
same type and status. {"Case IDs were explicitly requested. Review them before sharing this report." if include_case_ids else "The report contains no case IDs."}
Assertion IDs, failure messages, and trace evidence are not included. This is an aggregate view, not a causal diagnosis.</p>
<table><thead><tr><th>Pattern</th><th>Assertion type</th><th>Status</th><th>Runs</th>
<th>Case occurrences</th><th>Run rate</th><th>Case rate</th>{reference_header}</tr></thead><tbody>{rendered_rows}</tbody></table>
</html>
"""
