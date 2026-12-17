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
    load_retrieval_results,
    render_retrieval_html,
)

EXAMPLE = Path(__file__).parents[1] / "examples" / "retrieval-benchmark.json"
RESULTS_EXAMPLE = Path(__file__).parents[1] / "examples" / "retrieval-results.example.json"


class RetrievalBenchmarkTests(unittest.TestCase):
    def test_example_reports_recall_precision_and_returned_context_cost(self):
        report = evaluate_retrieval_benchmark(load_retrieval_benchmark(EXAMPLE))

        self.assertEqual(report["summary"]["1"]["query_count"], 5)
        self.assertEqual(report["summary"]["1"]["macro_recall_at_k"], 0.75)
        self.assertEqual(report["summary"]["1"]["recall_evaluable_queries"], 4)
        self.assertEqual(report["summary"]["1"]["macro_precision_at_k"], 0.6)
        self.assertGreater(report["summary"]["3"]["retrieved_output_bytes"],
                           report["summary"]["1"]["retrieved_output_bytes"])

    def test_imported_results_example_is_scored_without_query_or_chunk_text(self):
        benchmark = load_retrieval_benchmark(EXAMPLE)
        results = load_retrieval_results(RESULTS_EXAMPLE, benchmark)

        report = evaluate_retrieval_benchmark(benchmark, retrieval_results=results)

        self.assertEqual(report["retriever"], "illustrative-example-ranker")
        self.assertEqual(report["summary"]["5"]["query_count"], 5)
        self.assertNotIn("query", report["queries"][0])
        self.assertNotIn(benchmark["chunks"][0]["text"], json.dumps(report))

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

    def test_required_and_forbidden_chunk_constraints_gate_each_cutoff(self):
        benchmark = {
            "schema_version": 1,
            "id": "memory-constraints",
            "top_k": [1, 2],
            "chunks": [
                {"id": "required", "text": "alpha policy"},
                {"id": "forbidden", "text": "alpha secret"},
            ],
            "queries": [{
                "id": "query",
                "text": "alpha",
                "relevant_chunk_ids": ["required"],
                "must_retrieve_chunk_ids": ["required"],
                "must_not_retrieve_chunk_ids": ["forbidden"],
            }],
        }

        report = evaluate_retrieval_benchmark(benchmark)

        self.assertEqual(report["gate"]["status"], "fail")
        self.assertTrue(report["queries"][0]["top_k"]["1"]["constraints_satisfied"])
        self.assertFalse(report["queries"][0]["top_k"]["2"]["constraints_satisfied"])
        self.assertEqual(report["gate"]["failures"], [{
            "query_id": "query",
            "top_k": 2,
            "missing_required_chunk_ids": [],
            "retrieved_forbidden_chunk_ids": ["forbidden"],
        }])

    def test_required_chunks_exceeding_cutoff_are_reported_as_infeasible(self):
        benchmark = {
            "schema_version": 1,
            "id": "infeasible-cutoff",
            "top_k": [1, 2],
            "chunks": [
                {"id": "required-a", "text": "alpha"},
                {"id": "required-b", "text": "beta"},
            ],
            "queries": [{
                "id": "query",
                "text": "alpha beta",
                "relevant_chunk_ids": ["required-a", "required-b"],
                "must_retrieve_chunk_ids": ["required-a", "required-b"],
            }],
        }

        report = evaluate_retrieval_benchmark(benchmark)

        self.assertEqual(
            report["queries"][0]["top_k"]["1"]["constraints_satisfied"],
            None,
        )
        self.assertEqual(
            report["queries"][0]["top_k"]["1"]["constraint_status"],
            "infeasible",
        )
        self.assertEqual(report["gate"]["status"], "infeasible")
        self.assertEqual(report["gate"]["infeasible"], [{
            "query_id": "query",
            "top_k": 1,
            "required_chunk_ids": ["required-a", "required-b"],
        }])
        rendered = render_retrieval_html(report)
        self.assertIn("Infeasible constraints", rendered)
        self.assertIn("Required chunks exceed the cutoff", rendered)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "infeasible.json"
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            self.assertEqual(main(["retrieval-benchmark", str(path)]), 1)

    def test_retrieval_constraint_gate_fails_cli_and_renders_escaped_details(self):
        benchmark = {
            "schema_version": 1,
            "id": "<memory-gate>",
            "top_k": [1],
            "chunks": [{"id": "allowed", "text": "alpha"}],
            "queries": [{
                "id": "<query>",
                "text": "alpha",
                "relevant_chunk_ids": [],
                "must_retrieve_chunk_ids": ["missing"],
            }],
        }
        benchmark["chunks"].append({"id": "missing", "text": "beta"})

        report = evaluate_retrieval_benchmark(benchmark)
        rendered = render_retrieval_html(report)

        self.assertEqual(report["gate"]["status"], "fail")
        self.assertIn("&lt;query&gt;", rendered)
        self.assertNotIn("<query>", rendered)
        self.assertIn("missing", rendered)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "failing.json"
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            self.assertEqual(main(["retrieval-benchmark", str(path)]), 1)

    def test_loader_rejects_unknown_or_conflicting_retrieval_constraints(self):
        benchmark = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        benchmark["queries"][0]["must_retrieve_chunk_ids"] = ["not-a-chunk"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "unknown chunk IDs"):
                load_retrieval_benchmark(path)

            benchmark["queries"][0]["must_retrieve_chunk_ids"] = ["refund-policy"]
            benchmark["queries"][0]["must_not_retrieve_chunk_ids"] = ["refund-policy"]
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "cannot require and forbid"):
                load_retrieval_benchmark(path)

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

    def test_imported_rankings_use_shared_metrics_and_constraints(self):
        benchmark = {
            "schema_version": 1,
            "id": "external-search",
            "top_k": [1, 2],
            "chunks": [
                {"id": "required", "text": "private required chunk text"},
                {"id": "forbidden", "text": "private forbidden chunk text"},
                {"id": "other", "text": "private unrelated chunk text"},
            ],
            "queries": [{
                "id": "q1",
                "text": "private query words",
                "relevant_chunk_ids": ["required"],
                "must_retrieve_chunk_ids": ["required"],
                "must_not_retrieve_chunk_ids": ["forbidden"],
            }],
        }
        payload = {
            "schema_version": 1,
            "benchmark_id": "external-search",
            "retriever": "<script>fixture-ranker</script>",
            "results": [{"query_id": "q1", "ranked_chunk_ids": ["required", "forbidden"]}],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            imported = load_retrieval_results(path, benchmark)

        report = evaluate_retrieval_benchmark(benchmark, retrieval_results=imported)
        row = report["queries"][0]
        self.assertEqual(report["retriever"], "<script>fixture-ranker</script>")
        self.assertTrue(row["top_k"]["1"]["constraints_satisfied"])
        self.assertFalse(row["top_k"]["2"]["constraints_satisfied"])
        self.assertEqual(report["gate"]["status"], "fail")
        self.assertEqual(row["top_k"]["1"]["precision_at_k"], 1.0)
        self.assertNotIn("private required chunk text", json.dumps(report))
        self.assertNotIn("private query words", json.dumps(report))
        rendered = render_retrieval_html(report)
        self.assertIn("&lt;script&gt;fixture-ranker&lt;/script&gt;", rendered)
        self.assertNotIn("<script>fixture-ranker</script>", rendered)
        self.assertNotIn("private forbidden chunk text", rendered)

    def test_results_loader_rejects_mismatched_incomplete_and_invalid_rankings(self):
        benchmark = {
            "schema_version": 1,
            "id": "loader-validation",
            "top_k": [1, 2],
            "chunks": [{"id": "a", "text": "alpha"}, {"id": "b", "text": "beta"}],
            "queries": [
                {"id": "q1", "text": "alpha", "relevant_chunk_ids": ["a"]},
                {"id": "q2", "text": "beta", "relevant_chunk_ids": ["b"]},
            ],
        }
        valid = {
            "schema_version": 1,
            "benchmark_id": "loader-validation",
            "retriever": "fixture-ranker",
            "results": [
                {"query_id": "q1", "ranked_chunk_ids": ["a", "b"]},
                {"query_id": "q2", "ranked_chunk_ids": ["b", "a"]},
            ],
        }
        invalid_cases = [
            ({**valid, "benchmark_id": "different"}, "does not match"),
            ({**valid, "retriever": "\ud800"}, "valid UTF-8"),
            ({**valid, "results": valid["results"][:1]}, "exactly one row"),
            ({**valid, "results": [valid["results"][0], valid["results"][0]]}, "duplicate query_id"),
            ({**valid, "results": [{"query_id": "q1", "ranked_chunk_ids": ["a"]}, valid["results"][1]]}, "rank exactly 2"),
            ({**valid, "results": [{"query_id": "q1", "ranked_chunk_ids": ["a", "a"]}, valid["results"][1]]}, "duplicate chunk IDs"),
            ({**valid, "results": [{"query_id": "q1", "ranked_chunk_ids": ["a", "missing"]}, valid["results"][1]]}, "unknown chunk IDs"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            for payload, message in invalid_cases:
                with self.subTest(message=message):
                    path.write_text(json.dumps(payload), encoding="utf-8")
                    with self.assertRaisesRegex(InputError, message):
                        load_retrieval_results(path, benchmark)

    def test_cli_scores_imported_results_and_protects_input_paths(self):
        benchmark = {
            "schema_version": 1,
            "id": "cli-import",
            "top_k": [1],
            "chunks": [{"id": "required", "text": "alpha"}],
            "queries": [{
                "id": "q1",
                "text": "alpha",
                "relevant_chunk_ids": ["required"],
                "must_retrieve_chunk_ids": ["required"],
            }],
        }
        results = {
            "schema_version": 1,
            "benchmark_id": "cli-import",
            "retriever": "fixture-ranker",
            "results": [{"query_id": "q1", "ranked_chunk_ids": ["required"]}],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            benchmark_path = root / "benchmark.json"
            results_path = root / "results.json"
            report_path = root / "report.json"
            benchmark_path.write_text(json.dumps(benchmark), encoding="utf-8")
            results_path.write_text(json.dumps(results), encoding="utf-8")
            self.assertEqual(
                main([
                    "retrieval-benchmark",
                    str(benchmark_path),
                    "--results-json",
                    str(results_path),
                    "--json-out",
                    str(report_path),
                ]),
                0,
            )
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["retriever"], "fixture-ranker")
            self.assertEqual(
                main([
                    "retrieval-benchmark",
                    str(benchmark_path),
                    "--results-json",
                    str(results_path),
                    "--json-out",
                    str(results_path),
                ]),
                2,
            )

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
