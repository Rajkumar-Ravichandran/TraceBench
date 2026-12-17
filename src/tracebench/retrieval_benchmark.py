"""Measure local full-text retrieval quality and returned-context cost."""

from __future__ import annotations

import html
import json
import math
import re
import sqlite3
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)
from .privacy import redact

MAX_CHUNKS = 10_000
MAX_QUERIES = 1_000
MAX_TEXT_BYTES = 10 * 1024 * 1024
MAX_QUERY_BYTES = 1 * 1024 * 1024
MAX_RESULT_BYTES = 10 * 1024 * 1024
MAX_ID_BYTES = 512
MAX_TOP_K = 100
TOKEN_PATTERN = re.compile(r"[^\W_]+", re.UNICODE)


def load_retrieval_benchmark(path: str | Path) -> dict[str, Any]:
    """Load and validate a local retrieval benchmark JSON file."""
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except JSONNestingError as exc:
        raise InputError(f"retrieval benchmark contains {exc}") from exc
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        RecursionError,
    ) as exc:
        raise InputError(f"cannot read retrieval benchmark {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError("retrieval benchmark must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("retrieval benchmark schema_version must be 1")
    if not _valid_text(value.get("id")) or not value["id"].strip():
        raise InputError("retrieval benchmark id must be a non-empty string")

    chunks = value.get("chunks")
    queries = value.get("queries")
    if not isinstance(chunks, list) or not chunks or len(chunks) > MAX_CHUNKS:
        raise InputError(f"retrieval benchmark chunks must contain 1 to {MAX_CHUNKS} items")
    if not isinstance(queries, list) or not queries or len(queries) > MAX_QUERIES:
        raise InputError(f"retrieval benchmark queries must contain 1 to {MAX_QUERIES} items")
    top_k_values = value.get("top_k")
    if (
        not isinstance(top_k_values, list)
        or not top_k_values
        or any(type(k) is not int or not 1 <= k <= MAX_TOP_K for k in top_k_values)
        or len(set(top_k_values)) != len(top_k_values)
    ):
        raise InputError(f"retrieval benchmark top_k must be unique integers from 1 to {MAX_TOP_K}")

    chunk_ids: set[str] = set()
    total_text_bytes = 0
    for index, chunk in enumerate(chunks, 1):
        if not isinstance(chunk, dict):
            raise InputError(f"retrieval chunk {index} must be an object")
        chunk_id, text = chunk.get("id"), chunk.get("text")
        if not _valid_text(chunk_id) or not chunk_id.strip():
            raise InputError(f"retrieval chunk {index} id must be a non-empty string")
        if len(chunk_id.encode("utf-8")) > MAX_ID_BYTES:
            raise InputError(f"retrieval chunk {index} id exceeds {MAX_ID_BYTES} bytes")
        if chunk_id in chunk_ids:
            raise InputError(f"duplicate retrieval chunk id {chunk_id!r}")
        if not _valid_text(text) or not text.strip() or "\x00" in text:
            raise InputError(f"retrieval chunk {chunk_id!r} text must be non-empty UTF-8 without NUL")
        chunk_ids.add(chunk_id)
        total_text_bytes += len(text.encode("utf-8"))
        if total_text_bytes > MAX_TEXT_BYTES:
            raise InputError(f"retrieval benchmark text exceeds {MAX_TEXT_BYTES} bytes")

    query_ids: set[str] = set()
    total_query_bytes = 0
    for index, query in enumerate(queries, 1):
        if not isinstance(query, dict):
            raise InputError(f"retrieval query {index} must be an object")
        query_id, text = query.get("id"), query.get("text")
        relevant = query.get("relevant_chunk_ids")
        if not _valid_text(query_id) or not query_id.strip():
            raise InputError(f"retrieval query {index} id must be a non-empty string")
        if len(query_id.encode("utf-8")) > MAX_ID_BYTES:
            raise InputError(f"retrieval query {index} id exceeds {MAX_ID_BYTES} bytes")
        if query_id in query_ids:
            raise InputError(f"duplicate retrieval query id {query_id!r}")
        if not _valid_text(text) or not text.strip() or "\x00" in text:
            raise InputError(f"retrieval query {query_id!r} text must be non-empty UTF-8 without NUL")
        total_query_bytes += len(text.encode("utf-8"))
        if total_query_bytes > MAX_QUERY_BYTES:
            raise InputError(f"retrieval benchmark queries exceed {MAX_QUERY_BYTES} bytes")
        if not isinstance(relevant, list) or any(not _valid_text(item) for item in relevant):
            raise InputError(f"retrieval query {query_id!r} relevant_chunk_ids must be an array of IDs")
        if len(set(relevant)) != len(relevant):
            raise InputError(f"retrieval query {query_id!r} has duplicate relevant chunk IDs")
        missing = set(relevant) - chunk_ids
        if missing:
            raise InputError(f"retrieval query {query_id!r} refers to unknown chunk IDs")
        must_retrieve = query.get("must_retrieve_chunk_ids", [])
        must_not_retrieve = query.get("must_not_retrieve_chunk_ids", [])
        for field, values in (
            ("must_retrieve_chunk_ids", must_retrieve),
            ("must_not_retrieve_chunk_ids", must_not_retrieve),
        ):
            if not isinstance(values, list) or any(not _valid_text(item) for item in values):
                raise InputError(f"retrieval query {query_id!r} {field} must be an array of IDs")
            if len(values) != len(set(values)):
                raise InputError(f"retrieval query {query_id!r} {field} must not contain duplicate IDs")
            unknown = set(values) - chunk_ids
            if unknown:
                raise InputError(f"retrieval query {query_id!r} {field} refers to unknown chunk IDs")
        if set(must_retrieve) & set(must_not_retrieve):
            raise InputError(
                f"retrieval query {query_id!r} cannot require and forbid the same chunk ID"
            )
        query_ids.add(query_id)
    return value


def load_retrieval_results(path: str | Path, benchmark: dict[str, Any]) -> dict[str, Any]:
    """Load a ranked result export for the exact queries and chunks in a benchmark."""
    source = Path(path)
    try:
        with source.open("rb") as stream:
            raw = stream.read(MAX_RESULT_BYTES + 1)
        if len(raw) > MAX_RESULT_BYTES:
            raise InputError(f"retrieval results exceed {MAX_RESULT_BYTES} bytes")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except JSONNestingError as exc:
        raise InputError(f"retrieval results contain {exc}") from exc
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        RecursionError,
    ) as exc:
        raise InputError(f"cannot read retrieval results {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise InputError("retrieval results must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("retrieval results schema_version must be 1")
    if value.get("benchmark_id") != benchmark["id"]:
        raise InputError("retrieval results benchmark_id does not match the benchmark")
    retriever = value.get("retriever")
    if not isinstance(retriever, str) or not retriever.strip():
        raise InputError(f"retrieval results retriever must be a non-empty string up to {MAX_ID_BYTES} bytes")
    try:
        retriever_size = len(retriever.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise InputError("retrieval results retriever must be valid UTF-8") from exc
    if retriever_size > MAX_ID_BYTES:
        raise InputError(f"retrieval results retriever must be a non-empty string up to {MAX_ID_BYTES} bytes")

    rows = value.get("results")
    if not isinstance(rows, list) or len(rows) != len(benchmark["queries"]):
        raise InputError("retrieval results must contain exactly one row for every benchmark query")
    query_by_id = {query["id"]: query for query in benchmark["queries"]}
    chunk_ids = {chunk["id"] for chunk in benchmark["chunks"]}
    required_ranked_count = min(max(benchmark["top_k"]), len(chunk_ids))
    rankings: dict[str, list[str]] = {}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise InputError(f"retrieval result {index} must be an object")
        query_id = row.get("query_id")
        if not _valid_text(query_id) or query_id not in query_by_id:
            raise InputError(f"retrieval result {index} has an unknown query_id")
        if query_id in rankings:
            raise InputError(f"retrieval results contain duplicate query_id {query_id!r}")
        ranked_ids = row.get("ranked_chunk_ids")
        if not isinstance(ranked_ids, list) or len(ranked_ids) != required_ranked_count:
            raise InputError(
                f"retrieval result {query_id!r} must rank exactly {required_ranked_count} chunk IDs"
            )
        if any(not _valid_text(chunk_id) for chunk_id in ranked_ids):
            raise InputError(f"retrieval result {query_id!r} ranked_chunk_ids must be an array of IDs")
        if len(set(ranked_ids)) != len(ranked_ids):
            raise InputError(f"retrieval result {query_id!r} contains duplicate chunk IDs")
        if set(ranked_ids) - chunk_ids:
            raise InputError(f"retrieval result {query_id!r} contains unknown chunk IDs")
        rankings[query_id] = ranked_ids
    if set(rankings) != set(query_by_id):
        raise InputError("retrieval results must contain exactly one row for every benchmark query")
    return {"retriever": retriever.strip(), "rankings": rankings}


def evaluate_retrieval_benchmark(
    benchmark: dict[str, Any],
    *,
    include_query_text: bool = False,
    retrieval_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score the built-in FTS5 search or imported ranked IDs with common metrics."""
    connection = None
    try:
        if retrieval_results is None:
            connection = sqlite3.connect(":memory:")
            try:
                connection.execute(
                    "CREATE VIRTUAL TABLE chunks USING fts5(chunk_id UNINDEXED, body, tokenize='unicode61')"
                )
            except sqlite3.OperationalError as exc:
                raise InputError("SQLite was built without FTS5 support") from exc
            connection.executemany(
                "INSERT INTO chunks(chunk_id, body) VALUES (?, ?)",
                [(chunk["id"], chunk["text"]) for chunk in benchmark["chunks"]],
            )
        chunk_text = {chunk["id"]: chunk["text"] for chunk in benchmark["chunks"]}
        top_k_values = sorted(benchmark["top_k"])
        per_k = {
            k: {
                "precision": [],
                "recall": [],
                "retrieved_chunks": 0,
                "retrieved_output_bytes": 0,
                "estimated_output_tokens": 0,
            }
            for k in top_k_values
        }
        query_results = []
        gate_failures = []
        gate_infeasible = []

        for query in benchmark["queries"]:
            if retrieval_results is None:
                match_expression = _fts_expression(query["text"])
                matches = []
                if match_expression:
                    matches = connection.execute(
                        "SELECT chunk_id, body FROM chunks WHERE chunks MATCH ? "
                        "ORDER BY bm25(chunks), rowid LIMIT ?",
                        (match_expression, max(top_k_values)),
                    ).fetchall()
            else:
                matches = [
                    (chunk_id, chunk_text[chunk_id])
                    for chunk_id in retrieval_results["rankings"][query["id"]]
                ]
            relevant_ids = set(query["relevant_chunk_ids"])
            must_retrieve = set(query.get("must_retrieve_chunk_ids", []))
            must_not_retrieve = set(query.get("must_not_retrieve_chunk_ids", []))
            by_k = {}
            for k in top_k_values:
                selected = matches[:k]
                selected_ids = [item[0] for item in selected]
                selected_set = set(selected_ids)
                missing_required = sorted(must_retrieve - selected_set)
                retrieved_forbidden = sorted(must_not_retrieve & selected_set)
                infeasible_required = len(must_retrieve) > k
                if retrieved_forbidden:
                    constraints_satisfied = False
                    constraint_status = "fail"
                elif infeasible_required:
                    constraints_satisfied = None
                    constraint_status = "infeasible"
                elif must_retrieve:
                    constraints_satisfied = not missing_required
                    constraint_status = "pass" if constraints_satisfied else "fail"
                elif must_not_retrieve:
                    constraints_satisfied = True
                    constraint_status = "pass"
                else:
                    constraints_satisfied = None
                    constraint_status = "not_applicable"
                if infeasible_required:
                    gate_infeasible.append({
                        "query_id": query["id"],
                        "top_k": k,
                        "required_chunk_ids": sorted(must_retrieve),
                    })
                if constraints_satisfied is False:
                    gate_failures.append({
                        "query_id": query["id"],
                        "top_k": k,
                        "missing_required_chunk_ids": missing_required,
                        "retrieved_forbidden_chunk_ids": retrieved_forbidden,
                    })
                hits = len(set(selected_ids) & relevant_ids)
                denominator = min(k, len(benchmark["chunks"]))
                precision = hits / denominator
                recall = hits / len(relevant_ids) if relevant_ids else None
                output_bytes = sum(len(body.encode("utf-8")) for _, body in selected)
                output_tokens = sum(math.ceil(len(body.encode("utf-8")) / 4) for _, body in selected)
                by_k[str(k)] = {
                    "retrieved_chunk_ids": selected_ids,
                    "missing_required_chunk_ids": missing_required,
                    "retrieved_forbidden_chunk_ids": retrieved_forbidden,
                    "constraints_satisfied": constraints_satisfied,
                    "constraint_status": constraint_status,
                    "relevant_hits": hits,
                    "precision_at_k": precision,
                    "recall_at_k": recall,
                    "retrieved_output_bytes": output_bytes,
                    "estimated_output_tokens": output_tokens,
                }
                aggregate = per_k[k]
                aggregate["precision"].append(precision)
                if recall is not None:
                    aggregate["recall"].append(recall)
                aggregate["retrieved_chunks"] += len(selected)
                aggregate["retrieved_output_bytes"] += output_bytes
                aggregate["estimated_output_tokens"] += output_tokens
            query_result = {
                "id": query["id"],
                "relevant_chunk_ids": sorted(relevant_ids),
                "must_retrieve_chunk_ids": sorted(must_retrieve),
                "must_not_retrieve_chunk_ids": sorted(must_not_retrieve),
                "top_k": by_k,
            }
            if include_query_text:
                query_result["query"] = query["text"]
            query_results.append(query_result)

        summary = {
            str(k): {
                "macro_precision_at_k": _mean(result["precision"]),
                "macro_recall_at_k": _mean(result["recall"]),
                "recall_evaluable_queries": len(result["recall"]),
                "query_count": len(benchmark["queries"]),
                "retrieved_chunks": result["retrieved_chunks"],
                "retrieved_output_bytes": result["retrieved_output_bytes"],
                "estimated_output_tokens": result["estimated_output_tokens"],
            }
            for k, result in per_k.items()
        }
        if gate_failures:
            gate_status = "fail"
        elif gate_infeasible:
            gate_status = "infeasible"
        else:
            gate_status = "pass"
        return redact({
            "schema_version": 1,
            "benchmark_id": benchmark["id"],
            "retriever": (
                "SQLite FTS5 BM25 over Unicode tokenized chunks"
                if retrieval_results is None
                else retrieval_results["retriever"]
            ),
            "method": {
                "precision": "macro mean of relevant results divided by k (or corpus size when smaller)",
                "recall": "macro mean over queries with at least one labeled relevant chunk",
                "size_estimate": "sum(ceil(each returned chunk UTF-8 byte count / 4)), an approximate proxy",
                "scope": "retrieval outcomes only; does not measure answer quality",
            },
            "summary": summary,
            "queries": query_results,
            "gate": {
                "status": gate_status,
                "failures": gate_failures,
                "infeasible": gate_infeasible,
            },
        })
    finally:
        if connection is not None:
            connection.close()


def render_retrieval_html(report: dict[str, Any]) -> str:
    """Render an offline, escaped report with no raw chunk text."""
    summary_rows = "".join(
        "<tr>"
        f"<th>@{html.escape(k)}</th>"
        f"<td>{_percent(item['macro_precision_at_k'])}</td>"
        f"<td>{_percent(item['macro_recall_at_k'])}</td>"
        f"<td>{item['recall_evaluable_queries']} / {item['query_count']}</td>"
        f"<td>{item['retrieved_output_bytes']}</td>"
        f"<td>{item['estimated_output_tokens']}</td></tr>"
        for k, item in report["summary"].items()
    )
    query_sections = []
    for query in report["queries"]:
        rows = "".join(
            "<tr>"
            f"<th>@{html.escape(k)}</th>"
            f"<td>{html.escape(', '.join(result['retrieved_chunk_ids']) or 'No matches')}</td>"
            f"<td>{html.escape(result.get('constraint_status', 'not_applicable').replace('_', ' ').title())}</td>"
            f"<td>{html.escape(', '.join(result['missing_required_chunk_ids']) or 'None')}</td>"
            f"<td>{html.escape(', '.join(result['retrieved_forbidden_chunk_ids']) or 'None')}</td>"
            f"<td>{result['precision_at_k']:.1%}</td>"
            f"<td>{_percent(result['recall_at_k'])}</td>"
            f"<td>{result['retrieved_output_bytes']}</td></tr>"
            for k, result in query["top_k"].items()
        )
        query_sections.append(
            f"<section><h2>{html.escape(query['id'])}</h2>"
            + (
                f"<p><strong>Query</strong> {html.escape(query['query'])}</p>"
                if "query" in query
                else ""
            )
            + f"<p><strong>Labeled relevant chunk IDs</strong> "
            f"{html.escape(', '.join(query['relevant_chunk_ids']) or 'None')}</p>"
            f"<p><strong>Required chunk IDs</strong> {html.escape(', '.join(query.get('must_retrieve_chunk_ids', [])) or 'None')}</p>"
            f"<p><strong>Forbidden chunk IDs</strong> {html.escape(', '.join(query.get('must_not_retrieve_chunk_ids', [])) or 'None')}</p>"
            "<div class='table-wrap'><table><thead><tr><th>Cutoff</th><th>Retrieved chunk IDs</th>"
            "<th>Constraints</th><th>Missing required IDs</th><th>Retrieved forbidden IDs</th>"
            "<th>Precision</th><th>Recall</th><th>Output bytes</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></div></section>"
        )
    gate_failures = report.get("gate", {}).get("failures", [])
    gate_infeasible = report.get("gate", {}).get("infeasible", [])
    gate_failure_rows = "".join(
        "<li>"
        f"{html.escape(failure['query_id'])} @ {failure['top_k']}: missing "
        f"{html.escape(', '.join(failure['missing_required_chunk_ids']) or 'none')}; "
        "retrieved forbidden "
        f"{html.escape(', '.join(failure['retrieved_forbidden_chunk_ids']) or 'none')}"
        "</li>"
        for failure in gate_failures
    )
    gate_infeasible_rows = "".join(
        "<li>"
        f"{html.escape(item['query_id'])} @ {item['top_k']}: requires "
        f"{html.escape(', '.join(item['required_chunk_ids']))}"
        "</li>"
        for item in gate_infeasible
    )
    gate_messages = []
    if gate_failures:
        gate_messages.append("<h3>Failed constraints</h3><ul>" + gate_failure_rows + "</ul>")
    if gate_infeasible:
        gate_messages.append(
            "<h3>Infeasible constraints</h3><p>Required chunks exceed the cutoff.</p><ul>"
            + gate_infeasible_rows + "</ul>"
        )
    if not gate_messages:
        gate_messages.append("<p>No required/forbidden retrieval constraint failed.</p>")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline';">
<title>Retrieval benchmark: {html.escape(report['benchmark_id'])}</title>
<style>
*{{box-sizing:border-box}}body{{font:15px/1.5 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#172033}}
.table-wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;min-width:580px;margin:1rem 0 2rem;font-variant-numeric:tabular-nums}}
th,td{{border:1px solid #ccd3df;padding:.6rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}}th{{background:#f1f4f8}}
.note{{padding:1rem;background:#f5f8fc;border-left:4px solid #3478b8}}section{{margin-top:2rem}}
@media(max-width:600px){{body{{margin:1rem auto;padding:0 .7rem}}}}
</style></head><body><h1>Retrieval benchmark</h1>
<p>Benchmark <code>{html.escape(report['benchmark_id'])}</code>. Retriever: {html.escape(report['retriever'])}.</p>
<p class="note">Precision and recall use author-labeled relevant chunks. Output-token counts are a rough byte-based proxy. This lexical benchmark does not measure semantic retrieval or answer quality. Reports contain chunk IDs and metrics, not chunk text.</p>
<h2>Retrieval constraint gate</h2><p>Status: <strong>{html.escape(report.get('gate', {}).get('status', 'not reported'))}</strong></p>
{''.join(gate_messages)}
<h2>Aggregate results</h2><div class="table-wrap"><table><thead><tr><th>Cutoff</th><th>Macro precision</th><th>Macro recall</th><th>Recall coverage</th><th>Output bytes</th><th>Token estimate</th></tr></thead><tbody>{summary_rows}</tbody></table></div>
{''.join(query_sections)}</body></html>\n"""


def _fts_expression(query: str) -> str:
    """Quote Unicode alphanumeric terms so query text is not parsed as FTS syntax."""
    return " OR ".join(f'"{term}"' for term in TOKEN_PATTERN.findall(query))


def _valid_text(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _percent(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.1%}"
