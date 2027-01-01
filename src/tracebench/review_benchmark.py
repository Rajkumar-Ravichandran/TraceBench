"""Score structured code-review findings against labelled source-diff fixtures."""

from __future__ import annotations

import hashlib
import heapq
import html
import json
import math
import re
from itertools import combinations
from pathlib import Path, PurePosixPath
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .otel import MAX_INPUT_BYTES
from .privacy import redact

MAX_FILES = 500
MAX_DEFECTS = 500
MAX_REVIEW_AXES = 50
MAX_RUNS = 200
MAX_FINDINGS_PER_RUN = 1_000
MAX_MATCH_COMPARISONS = 2_000_000
MAX_MATCH_COMPARISONS_PER_RUN = 100_000
MAX_FINDING_SUMMARY_BYTES = 4 * 1024
MAX_ID_BYTES = 512
MAX_TEXT_BYTES = 10 * 1024 * 1024
_AXIS_PATTERN = re.compile(r"^[a-z][a-z0-9._-]{0,63}$")
_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)(ms|us|µs|μs|ns|s|m|h)")
_MEASUREMENT_KEYS = (
    "duration_seconds",
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
)


def _read_json(path: str | Path, label: str) -> dict[str, Any]:
    source = Path(path)
    try:
        with source.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(f"{label} exceeds the {MAX_INPUT_BYTES}-byte input limit")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except JSONNestingError as exc:
        raise InputError(f"{label} contains {exc}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError, RecursionError) as exc:
        raise InputError(f"cannot read {label} {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError(f"{label} must be a JSON object")
    return value


def _text(value: Any, field: str, *, max_bytes: int = MAX_ID_BYTES) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise InputError(f"{field} must be a non-empty string without NUL")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise InputError(f"{field} must be valid UTF-8") from exc
    if size > max_bytes:
        raise InputError(f"{field} exceeds {max_bytes} bytes")
    return value


def _axis(value: Any, field: str) -> str:
    axis = _text(value, field, max_bytes=64).casefold()
    if not _AXIS_PATTERN.fullmatch(axis):
        raise InputError(
            f"{field} must be a short identifier with letters, digits, '.', '_' or '-'."
        )
    return axis


def _duration_seconds(value: Any, field: str) -> float:
    """Parse a non-negative seconds value or a Go-style elapsed duration."""
    if type(value) in (int, float):
        seconds = float(value)
        if math.isfinite(seconds) and seconds >= 0:
            return seconds
        raise InputError(f"{field} must be a finite non-negative duration")
    if not isinstance(value, str) or not value:
        raise InputError(f"{field} must be a non-negative number or duration string")

    factors = {
        "h": 3600.0,
        "m": 60.0,
        "s": 1.0,
        "ms": 0.001,
        "us": 0.000001,
        "µs": 0.000001,
        "μs": 0.000001,
        "ns": 0.000000001,
    }
    ranks = {"h": 7, "m": 6, "s": 5, "ms": 4, "us": 3, "µs": 3, "μs": 3, "ns": 2}
    parts = list(_DURATION_PART.finditer(value))
    if not parts or "".join(part.group(0) for part in parts) != value:
        raise InputError(f"{field} must use a valid duration such as '45s' or '1m2.5s'")
    previous_rank = 8
    seen: set[str] = set()
    seconds = 0.0
    for part in parts:
        unit = part.group(2)
        if ranks[unit] >= previous_rank or unit in seen:
            raise InputError(f"{field} must use descending, unique duration units")
        previous_rank = ranks[unit]
        seen.add(unit)
        seconds += float(part.group(1)) * factors[unit]
    if not math.isfinite(seconds):
        raise InputError(f"{field} must be a finite non-negative duration")
    return seconds


def _review_measurements(value: Any, field: str) -> dict[str, int | float | None]:
    if not isinstance(value, dict):
        raise InputError(f"{field} must be an object")
    unknown = sorted(set(value) - set(_MEASUREMENT_KEYS))
    if unknown:
        raise InputError(f"{field} contains unknown measurement {unknown[0]!r}")
    normalized: dict[str, int | float | None] = {}
    for name in _MEASUREMENT_KEYS:
        if name not in value:
            continue
        raw = value[name]
        if raw is None:
            continue
        if name == "duration_seconds":
            normalized[name] = _duration_seconds(raw, f"{field}.{name}")
        elif type(raw) is int and 0 <= raw < 2**63:
            normalized[name] = raw
        else:
            raise InputError(f"{field}.{name} must be a non-negative int64")
    return normalized


def _line_range(item: dict[str, Any], field: str, line_count: int) -> tuple[int, int]:
    start, end = item.get("start_line"), item.get("end_line")
    if (type(start) is not int or type(end) is not int or start < 1 or end < start
            or end > line_count):
        raise InputError(f"{field} must be a valid 1-based line range within its source file")
    return start, end


def _safe_source_path(value: Any, field: str) -> str:
    path = _text(value, field)
    parsed = PurePosixPath(path)
    if (parsed.is_absolute() or ".." in parsed.parts or "\\" in path
            or path in {".", ""} or parsed.as_posix() != path):
        raise InputError(f"{field} must be a safe repository-relative POSIX path")
    return path


def load_review_benchmark(path: str | Path) -> dict[str, Any]:
    """Load a labelled, local source-diff fixture."""
    value = _read_json(path, "review benchmark")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("review benchmark schema_version must be 1")
    benchmark_id = _text(value.get("id"), "review benchmark id")
    files = value.get("files")
    defects = value.get("defects")
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise InputError(f"review benchmark files must contain 1 to {MAX_FILES} items")
    if not isinstance(defects, list) or not 1 <= len(defects) <= MAX_DEFECTS:
        raise InputError(f"review benchmark defects must contain 1 to {MAX_DEFECTS} items")

    source_by_path: dict[str, dict[str, Any]] = {}
    source_bytes = 0
    for index, item in enumerate(files, 1):
        field = f"review file {index}"
        if not isinstance(item, dict):
            raise InputError(f"{field} must be an object")
        file_path = _safe_source_path(item.get("path"), f"{field} path")
        if file_path in source_by_path:
            raise InputError(f"duplicate review file path {file_path!r}")
        content = item.get("content")
        if not isinstance(content, str) or "\x00" in content:
            raise InputError(f"{field} content must be UTF-8 text without NUL")
        try:
            source_bytes += len(content.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise InputError(f"{field} content must be valid UTF-8") from exc
        if source_bytes > MAX_TEXT_BYTES:
            raise InputError(f"review benchmark source text exceeds {MAX_TEXT_BYTES} bytes")
        lines = content.splitlines()
        if not lines:
            raise InputError(f"{field} content must contain at least one line")
        changed = item.get("changed_ranges")
        if not isinstance(changed, list) or not changed:
            raise InputError(f"{field} changed_ranges must be a non-empty array")
        changed_ranges = []
        for range_index, line_range in enumerate(changed, 1):
            if not isinstance(line_range, dict):
                raise InputError(f"{field} changed_ranges item {range_index} must be an object")
            changed_ranges.append(_line_range(line_range, f"{field} changed_ranges item {range_index}", len(lines)))
        source_by_path[file_path] = {
            "content": content,
            "lines": lines,
            "changed_ranges": changed_ranges,
        }

    defect_ids: set[str] = set()
    normalized_defects = []
    for index, defect in enumerate(defects, 1):
        field = f"review defect {index}"
        if not isinstance(defect, dict):
            raise InputError(f"{field} must be an object")
        defect_id = _text(defect.get("id"), f"{field} id")
        if defect_id in defect_ids:
            raise InputError(f"duplicate review defect id {defect_id!r}")
        file_path = _safe_source_path(defect.get("file"), f"{field} file")
        if file_path not in source_by_path:
            raise InputError(f"{field} refers to unknown file {file_path!r}")
        lines = source_by_path[file_path]["lines"]
        start, end = _line_range(defect, field, len(lines))
        if not any(start <= changed_end and changed_start <= end
                   for changed_start, changed_end in source_by_path[file_path]["changed_ranges"]):
            raise InputError(f"{field} must overlap a declared changed range")
        category = _text(defect.get("category"), f"{field} category").casefold()
        axis = _axis(defect.get("axis", "general"), f"{field} axis")
        evidence_lines = defect.get("evidence_lines")
        if (not isinstance(evidence_lines, list) or not evidence_lines
                or any(type(line) is not int or not start <= line <= end for line in evidence_lines)
                or len(evidence_lines) != len(set(evidence_lines))):
            raise InputError(f"{field} evidence_lines must be unique line numbers within the defect range")
        defect_ids.add(defect_id)
        normalized_defects.append({
            "id": defect_id,
            "file": file_path,
            "start_line": start,
            "end_line": end,
            "category": category,
            "axis": axis,
            "evidence_lines": sorted(evidence_lines),
        })
    normalized_defects.sort(key=lambda item: item["id"])
    if len({item["axis"] for item in normalized_defects}) > MAX_REVIEW_AXES:
        raise InputError(f"review benchmark may use at most {MAX_REVIEW_AXES} axes")
    return {
        "schema_version": 1,
        "id": benchmark_id,
        "files": source_by_path,
        "defects": normalized_defects,
    }


def load_review_results(path: str | Path, benchmark: dict[str, Any]) -> dict[str, Any]:
    """Load review runs that target the exact benchmark and validate every location."""
    return _validate_review_results_object(_read_json(path, "review results"), benchmark)


def _validate_review_results_object(
    value: dict[str, Any], benchmark: dict[str, Any]
) -> dict[str, Any]:
    """Validate canonical result data from a file or a supported report adapter."""
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("review results schema_version must be 1")
    if value.get("benchmark_id") != benchmark["id"]:
        raise InputError("review results benchmark_id does not match the benchmark")
    runs = value.get("runs")
    if not isinstance(runs, list) or not 1 <= len(runs) <= MAX_RUNS:
        raise InputError(f"review results runs must contain 1 to {MAX_RUNS} items")
    run_ids: set[str] = set()
    normalized_runs = []
    for index, run in enumerate(runs, 1):
        field = f"review run {index}"
        if not isinstance(run, dict):
            raise InputError(f"{field} must be an object")
        run_id = _text(run.get("id"), f"{field} id")
        reviewer = _text(run.get("reviewer"), f"{field} reviewer")
        if run_id in run_ids:
            raise InputError(f"duplicate review run id {run_id!r}")
        findings = run.get("findings")
        if not isinstance(findings, list) or len(findings) > MAX_FINDINGS_PER_RUN:
            raise InputError(f"{field} findings must be an array of at most {MAX_FINDINGS_PER_RUN} items")
        reviewed_files = run.get("reviewed_files")
        normalized_reviewed_files = None
        if reviewed_files is not None:
            if not isinstance(reviewed_files, list) or len(reviewed_files) > MAX_FILES:
                raise InputError(f"{field} reviewed_files must be an array of at most {MAX_FILES} paths")
            normalized_reviewed_files = []
            for file_index, value_path in enumerate(reviewed_files, 1):
                file_path = _safe_source_path(value_path, f"{field} reviewed_files item {file_index}")
                if file_path not in benchmark["files"]:
                    raise InputError(f"{field} reviewed_files contains unknown file {file_path!r}")
                if file_path in normalized_reviewed_files:
                    raise InputError(f"{field} reviewed_files contains duplicate file {file_path!r}")
                normalized_reviewed_files.append(file_path)
        reported_files_reviewed = run.get("reported_files_reviewed")
        if reported_files_reviewed is not None and (
            type(reported_files_reviewed) is not int
            or not 0 <= reported_files_reviewed <= len(benchmark["files"])
        ):
            raise InputError(
                f"{field} reported_files_reviewed must be between 0 and the benchmark file count"
            )
        if (
            normalized_reviewed_files is not None
            and reported_files_reviewed is not None
            and len(normalized_reviewed_files) != reported_files_reviewed
        ):
            raise InputError(
                f"{field} reported_files_reviewed does not match reviewed_files"
            )
        raw_measurements = run.get("measurements")
        measurements = (
            None
            if raw_measurements is None
            else _review_measurements(raw_measurements, f"{field} measurements")
        )
        finding_ids: set[str] = set()
        normalized_findings = []
        for finding_index, finding in enumerate(findings, 1):
            finding_field = f"{field} finding {finding_index}"
            if not isinstance(finding, dict):
                raise InputError(f"{finding_field} must be an object")
            finding_id = _text(finding.get("id"), f"{finding_field} id")
            if finding_id in finding_ids:
                raise InputError(f"duplicate finding id {finding_id!r} in run {run_id!r}")
            file_path = _safe_source_path(finding.get("file"), f"{finding_field} file")
            if file_path not in benchmark["files"]:
                raise InputError(f"{finding_field} refers to unknown file {file_path!r}")
            start, end = _line_range(finding, finding_field, len(benchmark["files"][file_path]["lines"]))
            category = _text(finding.get("category"), f"{finding_field} category").casefold()
            axis = _axis(finding.get("axis", "general"), f"{finding_field} axis")
            summary = _text(
                finding.get("summary"),
                f"{finding_field} summary",
                max_bytes=MAX_FINDING_SUMMARY_BYTES,
            )
            evidence = finding.get("evidence", [])
            if not isinstance(evidence, list):
                raise InputError(f"{finding_field} evidence must be an array")
            normalized_evidence = []
            for evidence_index, item in enumerate(evidence, 1):
                evidence_field = f"{finding_field} evidence {evidence_index}"
                if not isinstance(item, dict) or type(item.get("line")) is not int:
                    raise InputError(f"{evidence_field} must contain an integer line and quote")
                line = item["line"]
                if not 1 <= line <= len(benchmark["files"][file_path]["lines"]):
                    raise InputError(f"{evidence_field} line is outside the source file")
                quote = _text(item.get("quote"), f"{evidence_field} quote", max_bytes=MAX_TEXT_BYTES)
                normalized_evidence.append({"line": line, "quote": quote})
            finding_ids.add(finding_id)
            normalized_findings.append({
                "id": finding_id,
                "file": file_path,
                "start_line": start,
                "end_line": end,
                "category": category,
                "axis": axis,
                "summary": summary,
                "evidence": normalized_evidence,
            })
        if len({item["axis"] for item in normalized_findings}) > MAX_REVIEW_AXES:
            raise InputError(f"{field} may use at most {MAX_REVIEW_AXES} axes")
        if normalized_reviewed_files is not None:
            reported_finding_files = {finding["file"] for finding in normalized_findings}
            unreported_files = sorted(reported_finding_files - set(normalized_reviewed_files))
            if unreported_files:
                raise InputError(
                    f"{field} reviewed_files omits file with a reported finding "
                    f"{unreported_files[0]!r}"
                )
        run_ids.add(run_id)
        if len(normalized_findings) * len(benchmark["defects"]) > MAX_MATCH_COMPARISONS_PER_RUN:
            raise InputError(
                f"{field} exceeds the {MAX_MATCH_COMPARISONS_PER_RUN}-comparison scoring limit"
            )
        normalized_run = {
            "id": run_id,
            "reviewer": reviewer,
            "findings": normalized_findings,
            "reviewed_files": normalized_reviewed_files,
            "reported_files_reviewed": reported_files_reviewed,
        }
        if measurements is not None:
            normalized_run["measurements"] = measurements
        normalized_runs.append(normalized_run)
    comparisons = sum(len(run["findings"]) for run in normalized_runs) * len(benchmark["defects"])
    if comparisons > MAX_MATCH_COMPARISONS:
        raise InputError(
            f"review results exceed the {MAX_MATCH_COMPARISONS}-comparison scoring limit"
        )
    normalized_runs.sort(key=lambda item: (item["reviewer"].casefold(), item["reviewer"], item["id"]))
    return {"schema_version": 1, "benchmark_id": benchmark["id"], "runs": normalized_runs}


def import_open_code_review_report(
    path: str | Path,
    benchmark: dict[str, Any],
    *,
    reviewer: str,
    run_id: str,
) -> dict[str, Any]:
    """Convert one complete Open Code Review JSON report to TraceBench results.

    The upstream report has file counts but no complete list of reviewed paths. The importer
    keeps that count as self-reported coverage and does not invent quoted evidence.
    """
    report = _read_json(path, "Open Code Review report")
    status = report.get("status")
    if not isinstance(status, str) or status not in {"complete", "success"}:
        raise InputError("Open Code Review report must have status 'complete' or 'success'")
    summary = report.get("summary")
    if not isinstance(summary, dict):
        raise InputError("Open Code Review report must contain a summary object")
    if "budget_exceeded" in summary and type(summary["budget_exceeded"]) is not bool:
        raise InputError("Open Code Review summary.budget_exceeded must be a boolean")
    if summary.get("budget_exceeded") is True:
        raise InputError("Open Code Review report exceeded its review budget")
    manifest = report.get("manifest")
    if manifest is not None:
        if not isinstance(manifest, dict):
            raise InputError("Open Code Review manifest must be an object")
        coverage = manifest.get("coverage")
        if coverage is not None and (
            not isinstance(coverage, dict)
            or type(coverage.get("failed", 0)) is not int
            or coverage.get("failed", 0) != 0
        ):
            raise InputError("Open Code Review manifest reports incomplete file coverage")
    tool_calls = report.get("tool_calls")
    if tool_calls is not None:
        if not isinstance(tool_calls, dict):
            raise InputError("Open Code Review tool_calls must be an object")
        failures = tool_calls.get("failure_by_tool", {})
        if not isinstance(failures, dict):
            raise InputError("Open Code Review failure_by_tool must be an object")
        comment_failures = failures.get("code_comment", 0)
        if type(comment_failures) is not int or comment_failures != 0:
            raise InputError("Open Code Review reports failed code-comment tools")
    files_reviewed = summary.get("files_reviewed")
    if (
        type(files_reviewed) is not int
        or not 0 <= files_reviewed <= len(benchmark["files"])
    ):
        raise InputError(
            "Open Code Review summary.files_reviewed must be between 0 and the benchmark file count"
        )
    measurements: dict[str, int | float | None] = {}
    if "elapsed" in summary and summary["elapsed"] is not None:
        measurements["duration_seconds"] = _duration_seconds(
            summary["elapsed"], "Open Code Review summary.elapsed"
        )
    for key in (
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "cache_read_tokens",
        "cache_write_tokens",
    ):
        if key in summary and summary[key] is not None:
            measurements[key] = _review_measurements(
                {key: summary[key]}, "Open Code Review summary"
            )[key]
    comments = report.get("comments")
    if not isinstance(comments, list) or len(comments) > MAX_FINDINGS_PER_RUN:
        raise InputError(
            f"Open Code Review comments must be an array of at most {MAX_FINDINGS_PER_RUN} items"
        )

    findings = []
    for index, comment in enumerate(comments, 1):
        field = f"Open Code Review comment {index}"
        if not isinstance(comment, dict):
            raise InputError(f"{field} must be an object")
        category = comment.get("category") or "uncategorized"
        findings.append({
            "id": f"ocr-{index:04d}",
            "file": comment.get("path"),
            "start_line": comment.get("start_line"),
            "end_line": comment.get("end_line"),
            "category": category,
            "summary": comment.get("content"),
            "evidence": [],
        })

    results = {
        "schema_version": 1,
        "benchmark_id": benchmark["id"],
        "runs": [{
            "id": _text(run_id, "review run id"),
            "reviewer": _text(reviewer, "reviewer"),
            "reported_files_reviewed": files_reviewed,
            **({"measurements": measurements} if measurements else {}),
            "findings": findings,
        }],
    }
    # Reuse the canonical validator for safe paths, line bounds, text limits, and IDs.
    return _validate_review_results_object(results, benchmark)


def _review_axis(item: dict[str, Any]) -> str:
    """Keep direct callers compatible with result objects created before axis support."""
    return item.get("axis", "general")


def _overlap(first: dict[str, Any], second: dict[str, Any]) -> int:
    if (
        first["file"] != second["file"]
        or first["category"] != second["category"]
        or _review_axis(first) != _review_axis(second)
    ):
        return 0
    return max(0, min(first["end_line"], second["end_line"])
               - max(first["start_line"], second["start_line"]) + 1)


def _maximum_matching(
    findings: list[dict[str, Any]],
    defects: list[dict[str, Any]],
    benchmark: dict[str, Any],
) -> dict[int, int]:
    """Maximize match count, then valid evidence count, with deterministic min-cost flow."""
    source = 0
    finding_base = 1
    defect_base = finding_base + len(findings)
    sink = defect_base + len(defects)
    graph: list[list[list[int]]] = [[] for _ in range(sink + 1)]
    matching_edges: dict[int, list[tuple[int, list[int]]]] = {}

    def add_edge(start: int, end: int, cost: int) -> list[int]:
        forward = [end, len(graph[end]), 1, cost]
        reverse = [start, len(graph[start]), 0, -cost]
        graph[start].append(forward)
        graph[end].append(reverse)
        return forward

    valid_by_finding: dict[int, dict[int, bool]] = {}
    for finding_index, finding in enumerate(findings):
        add_edge(source, finding_base + finding_index, 0)
        valid_by_finding[finding_index] = {}
        matching_edges[finding_index] = []
        for defect_index, defect in enumerate(defects):
            if not _overlap(finding, defect):
                continue
            evidence_valid = _evidence_is_valid(finding, defect, benchmark)
            valid_by_finding[finding_index][defect_index] = evidence_valid
            edge = add_edge(
                finding_base + finding_index,
                defect_base + defect_index,
                -1 if evidence_valid else 0,
            )
            matching_edges[finding_index].append((defect_index, edge))
    for defect_index in range(len(defects)):
        add_edge(defect_base + defect_index, sink, 0)

    # These initial shortest-path potentials make every available reduced edge cost non-negative.
    potential = [0] * len(graph)
    for defect_index in range(len(defects)):
        potential[defect_base + defect_index] = -1 if any(
            valid_by_finding[index].get(defect_index, False) for index in valid_by_finding
        ) else 0
    potential[sink] = min((potential[defect_base + index] for index in range(len(defects))), default=0)

    while True:
        distance: list[int | None] = [None] * len(graph)
        previous: list[tuple[int, int] | None] = [None] * len(graph)
        distance[source] = 0
        queue: list[tuple[int, int]] = [(0, source)]
        while queue:
            current_distance, node = heapq.heappop(queue)
            if distance[node] != current_distance:
                continue
            for edge_index, edge in enumerate(graph[node]):
                target, _, capacity, cost = edge
                if capacity == 0:
                    continue
                reduced_cost = cost + potential[node] - potential[target]
                next_distance = current_distance + reduced_cost
                if distance[target] is None or next_distance < distance[target]:
                    distance[target] = next_distance
                    previous[target] = (node, edge_index)
                    heapq.heappush(queue, (next_distance, target))
        if distance[sink] is None:
            break
        for node, value in enumerate(distance):
            if value is not None:
                potential[node] += value
        node = sink
        while node != source:
            parent, edge_index = previous[node]  # type: ignore[misc]
            edge = graph[parent][edge_index]
            edge[2] -= 1
            graph[node][edge[1]][2] += 1
            node = parent

    return {
        finding_index: defect_index
        for finding_index, edges in matching_edges.items()
        for defect_index, edge in edges
        if edge[2] == 0
    }


def _evidence_is_valid(finding: dict[str, Any], defect: dict[str, Any], benchmark: dict[str, Any]) -> bool:
    source_lines = benchmark["files"][finding["file"]]["lines"]
    for item in finding["evidence"]:
        line = item["line"]
        if line in defect["evidence_lines"] and item["quote"] in source_lines[line - 1]:
            return True
    return False


def _score_run(run: dict[str, Any], benchmark: dict[str, Any]) -> dict[str, Any]:
    findings = sorted(run["findings"], key=lambda item: item["id"])
    defects = benchmark["defects"]
    if len(findings) * len(defects) > MAX_MATCH_COMPARISONS_PER_RUN:
        raise InputError(
            f"review run {run['id']!r} exceeds the {MAX_MATCH_COMPARISONS_PER_RUN}-comparison scoring limit"
        )
    matching = _maximum_matching(findings, defects, benchmark)
    matches = []
    for finding_index, defect_index in sorted(matching.items(), key=lambda pair: findings[pair[0]]["id"]):
        finding, defect = findings[finding_index], defects[defect_index]
        matches.append({
            "finding_id": finding["id"],
            "defect_id": defect["id"],
            "evidence_valid": _evidence_is_valid(finding, defect, benchmark),
        })
    true_positives = len(matches)
    false_positives = len(findings) - true_positives
    false_negatives = len(defects) - true_positives
    precision = true_positives / len(findings) if findings else 0.0
    recall = true_positives / len(defects)
    f1 = (2 * precision * recall / (precision + recall)) if precision + recall else 0.0
    evidence_valid = sum(item["evidence_valid"] for item in matches)
    axes: dict[str, dict[str, Any]] = {}
    axis_names = sorted(
        {_review_axis(item) for item in findings} | {_review_axis(item) for item in defects}
    )
    for axis in axis_names:
        axis_findings = [item for item in findings if _review_axis(item) == axis]
        axis_defects = [item for item in defects if _review_axis(item) == axis]
        axis_matching = _maximum_matching(axis_findings, axis_defects, benchmark)
        axis_true_positives = len(axis_matching)
        axis_false_positives = len(axis_findings) - axis_true_positives
        axis_false_negatives = len(axis_defects) - axis_true_positives
        axis_precision = (
            axis_true_positives / len(axis_findings) if axis_findings else 0.0
        )
        axis_recall = (
            axis_true_positives / len(axis_defects) if axis_defects else None
        )
        axis_f1 = (
            None
            if axis_recall is None
            else (
                2 * axis_precision * axis_recall / (axis_precision + axis_recall)
                if axis_precision + axis_recall
                else 0.0
            )
        )
        axis_evidence_valid = sum(
            _evidence_is_valid(axis_findings[finding_index], axis_defects[defect_index], benchmark)
            for finding_index, defect_index in axis_matching.items()
        )
        axes[axis] = {
            "findings": len(axis_findings),
            "defects": len(axis_defects),
            "true_positives": axis_true_positives,
            "false_positives": axis_false_positives,
            "false_negatives": axis_false_negatives,
            "precision": axis_precision,
            "recall": axis_recall,
            "f1": axis_f1,
            "evidence_valid_count": axis_evidence_valid,
            "evidence_valid_rate": (
                axis_evidence_valid / axis_true_positives
                if axis_true_positives
                else None
            ),
        }
    reviewed_files = run.get("reviewed_files")
    reported_file_count = (
        len(reviewed_files)
        if reviewed_files is not None
        else run.get("reported_files_reviewed")
    )
    matched_finding_ids = {item["finding_id"] for item in matches}
    matched_defect_ids = {item["defect_id"] for item in matches}
    signatures = sorted({
        (
            item["file"], item["category"], _review_axis(item), item["start_line"], item["end_line"],
            hashlib.sha256(" ".join(item["summary"].casefold().split()).encode("utf-8")).hexdigest(),
        )
        for item in findings
    })
    return {
        "id": run["id"],
        "reviewer": run["reviewer"],
        "metrics": {
            "findings": len(findings),
            "defects": len(defects),
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "evidence_valid_count": evidence_valid,
            "evidence_valid_rate": evidence_valid / true_positives if true_positives else None,
            "reviewed_file_count": reported_file_count,
            "benchmark_file_count": len(benchmark["files"]),
            "reviewed_file_coverage": (
                reported_file_count / len(benchmark["files"])
                if reported_file_count is not None
                else None
            ),
            "measurements": {
                name: (run.get("measurements") or {}).get(name)
                for name in _MEASUREMENT_KEYS
            },
        },
        "matches": matches,
        "axes": axes,
        "detected_defect_ids": sorted(item["defect_id"] for item in matches),
        "false_positive_finding_ids": sorted(
            finding["id"] for finding in findings if finding["id"] not in matched_finding_ids
        ),
        "missed_defect_ids": sorted(
            defect["id"] for defect in defects if defect["id"] not in matched_defect_ids
        ),
        "finding_signatures": [list(signature) for signature in signatures],
    }


def _jaccard(first: set[Any], second: set[Any]) -> float:
    union = first | second
    return len(first & second) / len(union) if union else 1.0


def evaluate_review_benchmark(benchmark: dict[str, Any], results: dict[str, Any]) -> dict[str, Any]:
    """Score detection, false positives, cited evidence, and reviewer repeatability."""
    if results.get("benchmark_id") != benchmark.get("id"):
        raise InputError("review results benchmark_id does not match the benchmark")
    benchmark = {
        **benchmark,
        "defects": sorted(benchmark["defects"], key=lambda defect: defect["id"]),
    }
    if len({_review_axis(item) for item in benchmark["defects"]}) > MAX_REVIEW_AXES:
        raise InputError(f"review benchmark may use at most {MAX_REVIEW_AXES} axes")
    for run in results["runs"]:
        if len({_review_axis(item) for item in run["findings"]}) > MAX_REVIEW_AXES:
            raise InputError(f"review run {run['id']!r} may use at most {MAX_REVIEW_AXES} axes")
    total_comparisons = sum(len(run["findings"]) for run in results["runs"]) * len(benchmark["defects"])
    if total_comparisons > MAX_MATCH_COMPARISONS:
        raise InputError(
            f"review results exceed the {MAX_MATCH_COMPARISONS}-comparison scoring limit"
        )
    ordered_runs = sorted(
        results["runs"],
        key=lambda run: (run["reviewer"].casefold(), run["reviewer"], run["id"]),
    )
    runs = [_score_run(run, benchmark) for run in ordered_runs]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        grouped.setdefault(run["reviewer"], []).append(run)
    reviewers = []
    for reviewer in sorted(grouped, key=lambda value: (value.casefold(), value)):
        reviewer_runs = grouped[reviewer]
        pairs = list(combinations(reviewer_runs, 2))
        finding_stability = [
            _jaccard({tuple(item) for item in first["finding_signatures"]},
                     {tuple(item) for item in second["finding_signatures"]})
            for first, second in pairs
        ]
        defect_stability = [
            _jaccard(set(first["detected_defect_ids"]), set(second["detected_defect_ids"]))
            for first, second in pairs
        ]
        metric_names = (
            "precision", "recall", "f1", "false_positives", "evidence_valid_rate",
            "reviewed_file_coverage",
        )
        axis_names = sorted(
            {axis for item in reviewer_runs for axis in item["axes"]}
        )
        reviewers.append({
            "reviewer": reviewer,
            "run_count": len(reviewer_runs),
            "mean": {
                name: (sum(run["metrics"][name] for run in reviewer_runs
                           if run["metrics"][name] is not None)
                       / sum(run["metrics"][name] is not None for run in reviewer_runs)
                       if any(run["metrics"][name] is not None for run in reviewer_runs) else None)
                for name in metric_names
            },
            "mean_by_axis": {
                axis: {
                    name: (
                        sum(item["axes"][axis][name] for item in reviewer_runs
                            if axis in item["axes"] and item["axes"][axis][name] is not None)
                        / sum(1 for item in reviewer_runs
                              if axis in item["axes"] and item["axes"][axis][name] is not None)
                        if any(axis in item["axes"] and item["axes"][axis][name] is not None
                               for item in reviewer_runs)
                        else None
                    )
                    for name in ("precision", "recall", "f1", "false_positives", "evidence_valid_rate")
                }
                for axis in axis_names
            },
            "measurement_means": {
                name: {
                    "mean": (
                        sum(
                            run["metrics"]["measurements"][name]
                            for run in reviewer_runs
                            if run["metrics"]["measurements"][name] is not None
                        )
                        / sum(
                            run["metrics"]["measurements"][name] is not None
                            for run in reviewer_runs
                        )
                        if any(
                            run["metrics"]["measurements"][name] is not None
                            for run in reviewer_runs
                        )
                        else None
                    ),
                    "measured_runs": sum(
                        run["metrics"]["measurements"][name] is not None
                        for run in reviewer_runs
                    ),
                }
                for name in _MEASUREMENT_KEYS
            },
            "stability": {
                "pairs": len(pairs),
                "finding_jaccard": sum(finding_stability) / len(finding_stability) if pairs else None,
                "detected_defect_jaccard": sum(defect_stability) / len(defect_stability) if pairs else None,
            },
        })
    for run in runs:
        run.pop("finding_signatures")
    return {
        "benchmark_id": benchmark["id"],
        "scope": "deterministic scoring on the declared source-diff fixtures; not a measure of general review quality",
        "definition": {
            "match": "same file, category, and review axis with overlapping 1-based line ranges",
            "evidence_valid": "at least one cited quote matches the source at a labelled evidence line",
            "reviewed_file_coverage": "self-reported reviewed file count divided by benchmark file count; null when not reported",
            "stability": "mean pairwise Jaccard similarity across repeated runs by reviewer",
            "duplicate_findings": "one-to-one matching prevents repeated findings from increasing defect recall",
        },
        "reviewers": reviewers,
        "runs": runs,
    }


def render_review_benchmark_html(report: dict[str, Any]) -> str:
    """Render a standalone, escaped HTML report without source or finding text."""
    safe = redact(report)
    cards = []
    axis_rows = []
    rows = []
    for reviewer in safe["reviewers"]:
        mean = reviewer["mean"]
        stability = reviewer["stability"]
        measurement_means = reviewer.get("measurement_means", {})
        cards.append(
            "<tr>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in (
                reviewer["reviewer"], reviewer["run_count"],
                _percent(mean["precision"]), _percent(mean["recall"]),
                _percent(mean["f1"]), _percent(mean["evidence_valid_rate"]),
                _percent(mean["reviewed_file_coverage"]),
                _percent(stability["finding_jaccard"]), _percent(stability["detected_defect_jaccard"]),
                _measurement_summary(measurement_means.get("duration_seconds"), "seconds"),
                _measurement_summary(measurement_means.get("input_tokens"), "count"),
                _measurement_summary(measurement_means.get("output_tokens"), "count"),
                _measurement_summary(measurement_means.get("total_tokens"), "count"),
                _measurement_summary(measurement_means.get("cache_read_tokens"), "count"),
                _measurement_summary(measurement_means.get("cache_write_tokens"), "count"),
            )) + "</tr>"
        )
    for run in safe["runs"]:
        metric = run["metrics"]
        for axis, axis_metric in run.get("axes", {}).items():
            axis_rows.append(
                "<tr>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in (
                    run["reviewer"], run["id"], axis, axis_metric["true_positives"],
                    axis_metric["false_positives"], axis_metric["false_negatives"],
                    _percent(axis_metric["precision"]), _percent(axis_metric["recall"]),
                    _percent(axis_metric["f1"]), _percent(axis_metric["evidence_valid_rate"]),
                )) + "</tr>"
            )
        rows.append(
            "<tr>" + "".join(f"<td>{html.escape(str(value))}</td>" for value in (
                run["reviewer"], run["id"], metric["true_positives"], metric["false_positives"],
                metric["false_negatives"], _percent(metric["evidence_valid_rate"]),
                _measurement_value((metric.get("measurements") or {}).get("duration_seconds"), "seconds"),
                _measurement_value((metric.get("measurements") or {}).get("input_tokens"), "count"),
                _measurement_value((metric.get("measurements") or {}).get("output_tokens"), "count"),
                _measurement_value((metric.get("measurements") or {}).get("total_tokens"), "count"),
                _measurement_value((metric.get("measurements") or {}).get("cache_read_tokens"), "count"),
                _measurement_value((metric.get("measurements") or {}).get("cache_write_tokens"), "count"),
                (
                    f"{metric['reviewed_file_count']}/{metric['benchmark_file_count']}"
                    if metric["reviewed_file_count"] is not None
                    else "—"
                ),
                ", ".join(run["false_positive_finding_ids"]) or "—",
                ", ".join(run["missed_defect_ids"]) or "—",
            )) + "</tr>"
        )
    return "".join([
        "<!doctype html><html lang=\"en\"><meta charset=\"utf-8\">",
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<title>TraceBench review benchmark</title>",
        "<style>body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#18212f}h1{font-size:1.8rem}p{max-width:75ch;color:#465365}.table-scroll{max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch;margin:1rem 0 2rem}.table-scroll:focus-visible{outline:2px solid #2563eb;outline-offset:2px}.scroll-hint{display:none}table{border-collapse:collapse;width:100%;margin:0}th,td{border:1px solid #cbd5e1;padding:.55rem;text-align:left}th{background:#eff6ff}caption{text-align:left;font-weight:700;padding:.5rem 0}@media(max-width:640px){.scroll-hint{display:block;margin:.35rem 0;color:#465365;font-size:.8rem}}</style>",
        "<body><h1>Review benchmark</h1><p>",
        html.escape(safe["scope"]),
        "</p><p>Benchmark: <code>", html.escape(safe["benchmark_id"]), "</code></p>",
        '<div class="table-scroll" role="region" aria-label="Reviewer means and repeated-run stability table" tabindex="0"><p class="scroll-hint">Scroll sideways to see all columns.</p><table><caption>Reviewer means and repeated-run stability</caption>',
        "<thead><tr><th>Reviewer</th><th>Runs</th><th>Precision</th><th>Recall</th><th>F1</th><th>Evidence valid</th><th>Reported file coverage</th><th>Finding stability</th><th>Defect stability</th><th>Mean seconds (measured runs)</th><th>Mean input tokens (measured runs)</th><th>Mean output tokens (measured runs)</th><th>Mean total tokens (measured runs)</th><th>Mean cache read tokens (measured runs)</th><th>Mean cache write tokens (measured runs)</th></tr></thead><tbody>",
        "".join(cards),
        '</tbody></table></div><div class="table-scroll" role="region" aria-label="Run results by review axis table" tabindex="0"><p class="scroll-hint">Scroll sideways to see all columns.</p><table><caption>Run results by review axis</caption>',
        "<thead><tr><th>Reviewer</th><th>Run</th><th>Axis</th><th>Detected</th><th>False positives</th><th>Missed</th><th>Precision</th><th>Recall</th><th>F1</th><th>Evidence valid</th></tr></thead><tbody>",
        "".join(axis_rows),
        '</tbody></table></div><div class="table-scroll" role="region" aria-label="Run results table" tabindex="0"><p class="scroll-hint">Scroll sideways to see all columns.</p><table><caption>Run results</caption>',
        "<thead><tr><th>Reviewer</th><th>Run</th><th>Detected</th><th>False positives</th><th>Missed</th><th>Evidence valid</th><th>Seconds</th><th>Input tokens</th><th>Output tokens</th><th>Total tokens</th><th>Cache read tokens</th><th>Cache write tokens</th><th>Files reported reviewed</th><th>False-positive findings</th><th>Missed defects</th></tr></thead><tbody>",
        "".join(rows), "</tbody></table></div></body></html>\n",
    ])


def _percent(value: Any) -> str:
    return "—" if value is None else f"{value:.1%}"


def _measurement_value(value: Any, kind: str) -> str:
    if value is None:
        return "—"
    if kind == "seconds":
        return f"{value:.2f}"
    return f"{value:,.0f}"


def _measurement_summary(value: dict[str, Any] | None, kind: str) -> str:
    if value is None:
        return "— (0)"
    mean = _measurement_value(value["mean"], kind)
    return f"{mean} ({value['measured_runs']})"
