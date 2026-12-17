from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.retrieval_benchmark import (
    MAX_QUERY_BYTES,
    MAX_TEXT_BYTES,
    evaluate_retrieval_benchmark,
    load_retrieval_benchmark,
    render_retrieval_html,
)

EXAMPLE = Path(__file__).parents[1] / "examples" / "retrieval-benchmark.json"


class RetrievalBenchmarkTests(unittest.TestCase):
    def test_example_reports_recall_precision_and_returned_context_cost(self):
        report = evaluate_retrieval_benchmark(load_retrieval_benchmark(EXAMPLE))

        self.assertEqual(report["summary"]["1"]["query_count"], 5)
        self.assertEqual(report["summary"]["1"]["macro_recall_at_k"], 0.75)
        self.assertEqual(report["summary"]["1"]["recall_evaluable_queries"], 4)
        self.assertEqual(report["summary"]["1"]["macro_precision_at_k"], 0.6)
        self.assertGreater(report["summary"]["3"]["retrieved_output_bytes"],
                           report["summary"]["1"]["retrieved_output_bytes"])

    def test_unicode_terms_and_empty_relevance_are_scored(self):
        report = evaluate_retrieval_benchmark(load_retrieval_benchmark(EXAMPLE))
        cases = {query["id"]: query for query in report["queries"]}

        self.assertEqual(
            cases["unicode-term"]["top_k"]["1"]["retrieved_chunk_ids"],
            ["cafe-receipt"],
        )
        self.assertEqual(cases["paraphrase-gap"]["top_k"]["1"]["retrieved_chunk_ids"], [])
        self.assertEqual(cases["paraphrase-gap"]["top_k"]["1"]["recall_at_k"], 0.0)
        self.assertEqual(cases["false-positive"]["top_k"]["1"]["precision_at_k"], 0.0)
        self.assertIsNone(cases["false-positive"]["top_k"]["1"]["recall_at_k"])

    def test_fts_syntax_in_query_is_treated_as_search_text(self):
        benchmark = load_retrieval_benchmark(EXAMPLE)
        benchmark["queries"] = [{
            "id": "syntax",
            "text": '" OR * NEAR(test)',
            "relevant_chunk_ids": [],
        }]

        report = evaluate_retrieval_benchmark(benchmark)

        self.assertIn("syntax", [item["id"] for item in report["queries"]])

    def test_repeated_evaluation_is_deterministic(self):
        benchmark = load_retrieval_benchmark(EXAMPLE)

        self.assertEqual(
            evaluate_retrieval_benchmark(benchmark),
            evaluate_retrieval_benchmark(benchmark),
        )

    def test_ties_use_input_order_as_a_stable_tiebreaker(self):
        benchmark = {
            "id": "tie-break",
            "top_k": [1],
            "chunks": [
                {"id": "first", "text": "same matching text"},
                {"id": "second", "text": "same matching text"},
            ],
            "queries": [{"id": "q", "text": "matching", "relevant_chunk_ids": ["first"]}],
        }

        result = evaluate_retrieval_benchmark(benchmark)

        self.assertEqual(result["queries"][0]["top_k"]["1"]["retrieved_chunk_ids"], ["first"])

    def test_loader_rejects_duplicate_ids_unknown_labels_and_boolean_cutoffs(self):
        value = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            value["chunks"].append(value["chunks"][0])
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate retrieval chunk id"):
                load_retrieval_benchmark(path)

            value = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            value["queries"][0]["relevant_chunk_ids"] = ["missing"]
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "unknown chunk IDs"):
                load_retrieval_benchmark(path)

            value["queries"][0]["relevant_chunk_ids"] = ["refund-policy"]
            value["top_k"] = [True]
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "top_k must be unique integers"):
                load_retrieval_benchmark(path)

    def test_loader_rejects_excessive_json_nesting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "deep-benchmark.json"
            path.write_text('{"ignored":' + "[" * 129 + "0" + "]" * 129 + "}")
            with self.assertRaisesRegex(InputError, "JSON nesting exceeds the 128-level limit"):
                load_retrieval_benchmark(path)

    def test_loader_enforces_input_text_limits(self):
        value = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            value["chunks"][0]["text"] = "x" * (MAX_TEXT_BYTES + 1)
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "text exceeds"):
                load_retrieval_benchmark(path)

            value = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            value["queries"][0]["text"] = "x" * (MAX_QUERY_BYTES + 1)
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "queries exceed"):
                load_retrieval_benchmark(path)

    def test_html_escapes_ids_and_discloses_proxy_limits_without_chunk_text(self):
        report = evaluate_retrieval_benchmark(load_retrieval_benchmark(EXAMPLE))
        report["benchmark_id"] = "<script>bad()</script>"
        report["queries"][0]["query"] = "<script>query()</script>"
        rendered = render_retrieval_html(report)

        self.assertNotIn("<script>bad()</script>", rendered)
        self.assertNotIn("<script>query()</script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("does not measure semantic retrieval or answer quality", rendered)
        self.assertNotIn("Refund period: 30 days", rendered)
        self.assertIn("Content-Security-Policy", rendered)

    def test_query_text_is_redacted_in_reports(self):
        benchmark = load_retrieval_benchmark(EXAMPLE)
        benchmark["queries"][0]["text"] = "contact private@example.test"

        report = evaluate_retrieval_benchmark(benchmark)

        self.assertNotIn("private@example.test", json.dumps(report))
        self.assertNotIn("query", report["queries"][0])
        self.assertNotIn("contact", json.dumps(report))

    def test_query_text_requires_explicit_opt_in_and_is_redacted_when_included(self):
        benchmark = load_retrieval_benchmark(EXAMPLE)
        benchmark["queries"][0]["text"] = "contact private@example.test"

        report = evaluate_retrieval_benchmark(benchmark, include_query_text=True)
        rendered = render_retrieval_html(report)

        self.assertIn("[REDACTED EMAIL]", report["queries"][0]["query"])
        self.assertNotIn("private@example.test", json.dumps(report))
        self.assertIn("contact [REDACTED EMAIL]", rendered)

    def test_cli_writes_reports_and_rejects_overwriting_input(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            self.assertEqual(main([
                "retrieval-benchmark", str(EXAMPLE),
                "--json-out", str(output / "report.json"),
                "--html-out", str(output / "report.html"),
            ]), 0)
            report = json.loads((output / "report.json").read_text())
            self.assertIn("summary", report)
            self.assertIn("Retrieval benchmark", (output / "report.html").read_text())
            self.assertEqual(main([
                "retrieval-benchmark", str(EXAMPLE), "--json-out", str(EXAMPLE),
            ]), 2)

    def test_cli_omits_queries_unless_user_requests_them(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "report.json"
            self.assertEqual(main([
                "retrieval-benchmark", str(EXAMPLE), "--json-out", str(output),
            ]), 0)
            report = json.loads(output.read_text())
            self.assertNotIn("query", report["queries"][0])

            self.assertEqual(main([
                "retrieval-benchmark", str(EXAMPLE), "--json-out", str(output),
                "--include-query-text",
            ]), 0)
            report = json.loads(output.read_text())
            self.assertIn("query", report["queries"][0])


if __name__ == "__main__":
    unittest.main()
