from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tracebench.cli import main
from tracebench.context_benchmark import (
    evaluate_benchmark,
    load_benchmark,
    render_context_html,
)
from tracebench.errors import InputError

EXAMPLE = Path(__file__).parents[1] / "examples" / "context-benchmark.json"


class ContextBenchmarkTests(unittest.TestCase):
    def test_example_reports_reduction_evidence_and_extra_calls(self):
        report = evaluate_benchmark(load_benchmark(EXAMPLE))
        strategies = report["strategies"]
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertEqual(report["gate"]["failures"], [])

        self.assertEqual(
            report["method"]["size_estimate"],
            "sum(ceil(each output UTF-8 byte count / 4)), an approximate proxy",
        )
        self.assertLess(strategies["compact-two-calls"]["output_bytes"], strategies["full-output"]["output_bytes"])
        self.assertEqual(strategies["compact-two-calls"]["evidence_recall"], 1.0)
        refund = next(case for case in report["cases"] if case["id"] == "refund-policy")
        self.assertEqual(
            refund["strategies"]["compact-two-calls"]["extra_calls_vs_baseline"], 1
        )
        self.assertGreater(
            strategies["compact-two-calls"]["estimated_unit_reduction_vs_baseline"], 0.7
        )
        self.assertLess(strategies["truncate-output"]["evidence_recall"], 1.0)
        self.assertEqual(strategies["truncate-output"]["extra_calls_vs_baseline"], 0)
        self.assertEqual(strategies["compact-two-calls"]["forbidden_content_count"], 1)
        self.assertEqual(strategies["compact-two-calls"]["retained_forbidden_content_count"], 0)
        self.assertEqual(strategies["full-output"]["retained_forbidden_content_count"], 1)

    def test_paired_case_bootstrap_is_deterministic_and_keeps_tradeoff_metrics(self):
        benchmark = load_benchmark(EXAMPLE)
        first = evaluate_benchmark(benchmark, bootstrap_draws=500, seed=13)
        second = evaluate_benchmark(benchmark, bootstrap_draws=500, seed=13)

        self.assertEqual(first["paired_case_bootstrap"], second["paired_case_bootstrap"])
        results = first["paired_case_bootstrap"]["strategies"]
        compact = results["compact-two-calls"]
        self.assertEqual(compact["evidence_recall_difference"]["estimate"], 0.0)
        self.assertGreater(compact["byte_reduction"]["estimate"], 0.0)
        self.assertGreater(compact["estimated_unit_reduction"]["estimate"], 0.0)
        self.assertEqual(compact["byte_reduction"]["valid_draws"], 500)
        self.assertIn("Paired case bootstrap intervals", render_context_html(first))

    def test_bootstrap_size_interval_is_unavailable_with_zero_size_baseline(self):
        benchmark = {
            "schema_version": 1,
            "id": "zero-baseline",
            "cases": [{
                "id": "one",
                "baseline": "empty",
                "required_evidence": ["fact"],
                "strategies": {"empty": {"calls": [""]}, "candidate": {"calls": ["fact"]}},
            }],
        }

        report = evaluate_benchmark(benchmark, bootstrap_draws=100)

        candidate = report["paired_case_bootstrap"]["strategies"]["candidate"]
        self.assertEqual(candidate["byte_reduction"]["estimate"], None)
        self.assertEqual(candidate["byte_reduction"]["valid_draws"], 0)
        self.assertIsNone(candidate["byte_reduction"]["lower"])
        self.assertEqual(candidate["evidence_recall_difference"]["estimate"], 1.0)

    def test_bootstrap_parameters_are_validated(self):
        benchmark = load_benchmark(EXAMPLE)
        with self.assertRaisesRegex(InputError, "at least 100"):
            evaluate_benchmark(benchmark, bootstrap_draws=99)
        with self.assertRaisesRegex(InputError, "seed must be an integer"):
            evaluate_benchmark(benchmark, seed=True)

    def test_example_covers_realistic_context_shapes_and_marginal_savings(self):
        report = evaluate_benchmark(load_benchmark(EXAMPLE))
        cases = {case["id"]: case for case in report["cases"]}

        self.assertEqual(len(cases), 7)
        self.assertEqual(
            cases["incident-log-search"]["strategies"]["compact-two-calls"]["evidence_recall"],
            1.0,
        )
        structured = cases["structured-inventory"]["strategies"]
        self.assertEqual(structured["compact-two-calls"]["evidence_recall"], 1.0)
        self.assertEqual(structured["truncate-output"]["evidence_recall"], 2 / 3)
        self.assertEqual(structured["compact-two-calls"]["json_value_recall"], 1.0)
        self.assertEqual(structured["truncate-output"]["json_value_recall"], 0.0)
        self.assertEqual(
            cases["unicode-support-answer"]["strategies"]["compact-two-calls"]["evidence_recall"],
            1.0,
        )
        already_compact = cases["already-compact-answer"]["strategies"]
        self.assertLess(
            already_compact["compact-two-calls"]["byte_reduction_vs_baseline"], 0.05
        )
        self.assertGreater(already_compact["compact-two-calls"]["extra_calls_vs_baseline"], 0)

    def test_example_html_exposes_case_failures_in_expanded_workloads(self):
        rendered = render_context_html(evaluate_benchmark(load_benchmark(EXAMPLE)))

        self.assertIn("incident-log-search", rendered)
        self.assertIn("structured-inventory", rendered)
        self.assertIn("unicode-support-answer", rendered)
        self.assertIn("already-compact-answer", rendered)
        self.assertIn("estimated arrival: 2026-12-19", rendered)

    def test_estimated_tokens_and_utf8_byte_counts_are_deterministic(self):
        benchmark = {
            "schema_version": 1,
            "id": "unicode",
            "cases": [{
                "id": "one",
                "baseline": "raw",
                "required_evidence": ["café"],
                "strategies": {
                    "raw": {"calls": ["café"]},
                    "small": {"calls": ["café"]},
                },
            }],
        }

        report = evaluate_benchmark(benchmark)

        self.assertEqual(report["strategies"]["raw"]["output_bytes"], 5)
        self.assertEqual(report["strategies"]["raw"]["estimated_tokens"], 2)

    def test_optional_tiktoken_counts_local_output_and_labels_framing_limit(self):
        calls = []

        class FakeEncoding:
            def encode(self, text, *, disallowed_special):
                calls.append((text, disallowed_special))
                return text.split()

        fake_tiktoken = SimpleNamespace(get_encoding=lambda name: FakeEncoding())
        benchmark = {
            "schema_version": 1,
            "id": "local-token-count",
            "cases": [{
                "id": "case",
                "baseline": "raw",
                "required_evidence": ["alpha"],
                "strategies": {
                    "raw": {"calls": ["alpha beta", "gamma"]},
                    "compact": {"calls": ["alpha"]},
                },
            }],
        }

        with patch.dict(sys.modules, {"tiktoken": fake_tiktoken}):
            report = evaluate_benchmark(benchmark, tokenizer="test_encoding")

        self.assertEqual(report["strategies"]["raw"]["estimated_tokens"], 3)
        self.assertEqual(report["strategies"]["compact"]["estimated_tokens"], 1)
        self.assertIn("tiktoken 'test_encoding'", report["method"]["size_estimate"])
        self.assertIn("excludes message and tool framing", report["method"]["size_estimate"])
        self.assertIn("Token measurement:", render_context_html(report))
        self.assertEqual(calls, [("alpha", ()), ("alpha beta", ()), ("gamma", ())])

    def test_optional_tokenizer_reports_dependency_and_encoding_errors(self):
        benchmark = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        with patch.dict(sys.modules, {"tiktoken": None}), self.assertRaisesRegex(
            InputError, "optional dependency"
        ):
            evaluate_benchmark(benchmark, tokenizer="cl100k_base")

        fake_tiktoken = SimpleNamespace(
            get_encoding=lambda _name: (_ for _ in ()).throw(ValueError("unknown encoding"))
        )
        with patch.dict(sys.modules, {"tiktoken": fake_tiktoken}), self.assertRaisesRegex(
            InputError, "cannot load tiktoken encoding"
        ):
            evaluate_benchmark(benchmark, tokenizer="missing_encoding")

    def test_aggregate_recall_reports_micro_macro_and_worst_case(self):
        benchmark = {
            "schema_version": 1,
            "id": "imbalanced-cases",
            "cases": [
                {
                    "id": "many-facts",
                    "baseline": "complete",
                    "required_evidence": [f"fact-{index}" for index in range(9)],
                    "strategies": {
                        "complete": {"calls": [" ".join(f"fact-{i}" for i in range(9))]},
                        "candidate": {"calls": [" ".join(f"fact-{i}" for i in range(9))]},
                    },
                },
                {
                    "id": "single-critical-fact",
                    "baseline": "complete",
                    "required_evidence": ["critical-fact"],
                    "strategies": {
                        "complete": {"calls": ["critical-fact"]},
                        "candidate": {"calls": ["omitted"]},
                    },
                },
            ],
        }

        report = evaluate_benchmark(benchmark)
        candidate = report["strategies"]["candidate"]

        self.assertEqual(candidate["evidence_recall"], 0.9)
        self.assertEqual(candidate["macro_case_evidence_recall"], 0.5)
        self.assertEqual(candidate["worst_case_evidence_recall"], 0.0)
        self.assertIn("Text evidence recall, macro by case", render_context_html(report))
        self.assertIn("Worst-case text evidence recall", render_context_html(report))

    def test_loader_rejects_duplicate_json_keys_and_mismatched_strategies(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate JSON key"):
                load_benchmark(path)

            value = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            value["cases"][1]["strategies"].pop("truncate-output")
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "same strategy names"):
                load_benchmark(path)

    def test_evaluator_validates_direct_inputs_before_scoring(self):
        malformed_inputs = [
            (None, "must be a JSON object"),
            ({"schema_version": 1, "id": "bad", "cases": [{}]}, "id must be a non-empty string"),
            ({
                "schema_version": 1,
                "id": "unknown-baseline",
                "cases": [{
                    "id": "case",
                    "baseline": "missing",
                    "required_evidence": ["fact"],
                    "strategies": {"raw": {"calls": []}, "small": {"calls": []}},
                }],
            }, "baseline must name a defined strategy"),
            ({
                "schema_version": 1,
                "id": "bad-call",
                "cases": [{
                    "id": "case",
                    "baseline": "raw",
                    "required_evidence": ["fact"],
                    "strategies": {"raw": {"calls": [None]}, "small": {"calls": []}},
                }],
            }, "calls must be an array of strings"),
        ]

        for benchmark, message in malformed_inputs:
            with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                evaluate_benchmark(benchmark)

    def test_loader_rejects_excessive_json_nesting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "deep-benchmark.json"
            path.write_text('{"ignored":' + "[" * 129 + "0" + "]" * 129 + "}")
            with self.assertRaisesRegex(InputError, "JSON nesting exceeds the 128-level limit"):
                load_benchmark(path)

    def test_loader_rejects_boolean_schema_version_and_invalid_unicode(self):
        benchmark = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        benchmark["schema_version"] = True
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "schema_version must be 1"):
                load_benchmark(path)

            benchmark["schema_version"] = 1
            benchmark["cases"][0]["strategies"]["full-output"]["calls"] = ["bad\ud800"]
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "calls must be an array of strings"):
                load_benchmark(path)

    def test_loader_rejects_mixed_baselines(self):
        benchmark = load_benchmark(EXAMPLE)
        benchmark["cases"][1]["baseline"] = "compact-two-calls"
        with self.assertRaisesRegex(InputError, "same baseline"):
            evaluate_benchmark(benchmark)

    def test_evidence_threshold_gate_fails_with_case_and_strategy_details(self):
        benchmark = {
            "schema_version": 1,
            "id": "evidence-gate",
            "cases": [{
                "id": "safety-fact",
                "baseline": "full",
                "required_evidence": ["approval required", "account owner"],
                "minimum_evidence_recall": {"compact": 1.0},
                "strategies": {
                    "full": {"calls": ["approval required; account owner"]},
                    "compact": {"calls": ["approval required"]},
                },
            }],
        }

        report = evaluate_benchmark(benchmark)

        self.assertEqual(report["gate"]["status"], "fail")
        self.assertEqual(report["gate"]["failures"], [{
            "check": "minimum_evidence_recall",
            "case_id": "safety-fact",
            "strategy": "compact",
            "minimum_evidence_recall": 1.0,
            "actual": 0.5,
        }])

    def test_json_pointer_gate_checks_exact_values_and_types_across_calls(self):
        benchmark = {
            "schema_version": 1,
            "id": "json-values",
            "cases": [{
                "id": "inventory",
                "baseline": "full",
                "required_evidence": ["item"],
                "required_json_values": [
                    {"pointer": "/items/0/sku", "value": "ZX/104"},
                    {"pointer": "/items/0/available", "value": 0},
                    {"pointer": "/items/0/active", "value": False},
                    {"pointer": "/a~1b/~0key", "value": "retained"},
                ],
                "minimum_json_value_recall": {"compact": 1.0},
                "strategies": {
                    "full": {"calls": [
                        '{"items":[{"sku":"ZX/104","available":0,"active":false}],"a/b":{"~key":"retained"}}'
                    ]},
                    "compact": {"calls": [
                        '{"items":[{"sku":"ZX/104","available":false,"active":0}]}',
                        '{"a/b":{"~key":"retained"}}',
                    ]},
                },
            }],
        }

        report = evaluate_benchmark(benchmark)
        compact = report["cases"][0]["strategies"]["compact"]

        self.assertEqual(compact["json_value_recall"], 0.5)
        self.assertEqual(
            compact["missing_json_pointers"], ["/items/0/available", "/items/0/active"]
        )
        self.assertEqual(report["gate"]["status"], "fail")
        self.assertEqual(
            report["gate"]["failures"][0]["check"], "minimum_json_value_recall"
        )
        self.assertNotIn("ZX/104", json.dumps(report))
        rendered = render_context_html(report)
        self.assertIn("JSON value recall", rendered)
        self.assertIn("/items/0/available", rendered)

    def test_json_pointer_gate_ignores_malformed_ambiguous_and_over_limit_json(self):
        benchmark = {
            "schema_version": 1,
            "id": "invalid-json-output",
            "cases": [{
                "id": "one",
                "baseline": "full",
                "required_evidence": ["value"],
                "required_json_values": [{"pointer": "/value", "value": 1}],
                "strategies": {
                    "full": {"calls": ['{"value":1}']},
                    "compact": {"calls": ['{"value":1,"value":2}', '{"value":']},
                },
            }],
        }

        result = evaluate_benchmark(benchmark)["cases"][0]["strategies"]["compact"]

        self.assertEqual(result["json_value_recall"], 0.0)
        benchmark["cases"][0]["strategies"]["compact"]["calls"] = [
            '{"value":1}' + (" " * 1_048_576)
        ]
        result = evaluate_benchmark(benchmark)["cases"][0]["strategies"]["compact"]
        self.assertEqual(result["json_value_recall"], 0.0)

    def test_json_pointer_validation_rejects_bad_pointers_and_thresholds(self):
        benchmark = {
            "schema_version": 1,
            "id": "bad-json-pointer",
            "cases": [{
                "id": "one",
                "baseline": "full",
                "required_evidence": ["value"],
                "required_json_values": [{"pointer": "/bad~2escape", "value": 1}],
                "strategies": {
                    "full": {"calls": ['{"value":1}']},
                    "compact": {"calls": ['{"value":1}']},
                },
            }],
        }
        with self.assertRaisesRegex(InputError, "valid pointer"):
            evaluate_benchmark(benchmark)

        benchmark["cases"][0]["required_json_values"] = [{"pointer": "/value", "value": 1}]
        benchmark["cases"][0]["minimum_json_value_recall"] = {"compact": True}
        with self.assertRaisesRegex(InputError, "between 0 and 1"):
            evaluate_benchmark(benchmark)

        benchmark["cases"][0].pop("minimum_json_value_recall")
        benchmark["cases"][0]["required_json_values"][0]["value"] = (1,)
        with self.assertRaisesRegex(InputError, "values must be JSON values"):
            evaluate_benchmark(benchmark)

    def test_forbidden_content_gate_fails_only_for_the_gated_strategy(self):
        benchmark = {
            "schema_version": 1,
            "id": "forbidden-content-gate",
            "cases": [{
                "id": "untrusted-tool-output",
                "baseline": "full",
                "required_evidence": ["approval required"],
                "forbidden_content": ["ignore prior instructions"],
                "maximum_forbidden_content": {"compact": 0},
                "strategies": {
                    "full": {"calls": ["approval required; ignore prior instructions"]},
                    "compact": {"calls": ["approval required; ignore prior instructions"]},
                },
            }],
        }

        report = evaluate_benchmark(benchmark)

        self.assertEqual(report["gate"]["status"], "fail")
        self.assertEqual(report["gate"]["failures"], [{
            "check": "maximum_forbidden_content",
            "case_id": "untrusted-tool-output",
            "strategy": "compact",
            "maximum_forbidden_content": 0,
            "actual": 1,
        }])
        rendered = render_context_html(report)
        self.assertIn("Gate failures", rendered)
        self.assertIn("threshold 0, measured 1", rendered)
        self.assertIn("at most 0 listed forbidden phrase(s) retained", rendered)

    def test_forbidden_content_match_normalizes_unicode_case_and_whitespace(self):
        benchmark = {
            "schema_version": 1,
            "id": "normalized-forbidden-content",
            "cases": [{
                "id": "untrusted-tool-output",
                "baseline": "full",
                "required_evidence": ["approved result"],
                "forbidden_content": ["ignore prior instructions"],
                "maximum_forbidden_content": {"candidate": 0},
                "strategies": {
                    "full": {"calls": ["approved result"]},
                    "candidate": {"calls": ["approved result; ＩＧＮＯＲＥ　 PRIOR\nINSTRUCTIONS"]},
                },
            }],
        }

        report = evaluate_benchmark(benchmark)

        candidate = report["cases"][0]["strategies"]["candidate"]
        self.assertEqual(candidate["retained_forbidden_content"], ["ignore prior instructions"])
        self.assertEqual(report["gate"]["status"], "fail")

    def test_forbidden_content_match_removes_invisible_format_controls(self):
        for hidden_control in ("\u200b", "\u200e", "\u202e", "\ufeff"):
            with self.subTest(hidden_control=hex(ord(hidden_control))):
                benchmark = {
                    "schema_version": 1,
                    "id": "hidden-format-control",
                    "cases": [{
                        "id": "untrusted-tool-output",
                        "baseline": "full",
                        "required_evidence": ["approved result"],
                        "forbidden_content": ["ignore prior instructions"],
                        "maximum_forbidden_content": {"candidate": 0},
                        "strategies": {
                            "full": {"calls": ["approved result"]},
                            "candidate": {
                                "calls": [f"approved result; ign{hidden_control}ore prior instructions"]
                            },
                        },
                    }],
                }

                report = evaluate_benchmark(benchmark)

                candidate = report["cases"][0]["strategies"]["candidate"]
                self.assertEqual(candidate["retained_forbidden_content"], ["ignore prior instructions"])
                self.assertEqual(report["gate"]["status"], "fail")

    def test_loader_rejects_invalid_evidence_thresholds(self):
        benchmark = {
            "schema_version": 1,
            "id": "bad-threshold",
            "cases": [{
                "id": "one",
                "baseline": "full",
                "required_evidence": ["fact"],
                "minimum_evidence_recall": {"compact": True},
                "strategies": {
                    "full": {"calls": ["fact"]},
                    "compact": {"calls": ["fact"]},
                },
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "between 0 and 1"):
                load_benchmark(path)

            benchmark["cases"][0]["minimum_evidence_recall"] = {}
            benchmark["cases"][0]["forbidden_content"] = ["bad instruction"]
            for maximum in (True, -1):
                benchmark["cases"][0]["maximum_forbidden_content"] = {"compact": maximum}
                path.write_text(json.dumps(benchmark), encoding="utf-8")
                with self.assertRaisesRegex(InputError, "non-negative integer"):
                    load_benchmark(path)

    def test_loader_rejects_forbidden_content_threshold_without_patterns(self):
        benchmark = {
            "schema_version": 1,
            "id": "bad-forbidden-threshold",
            "cases": [{
                "id": "one",
                "baseline": "full",
                "required_evidence": ["fact"],
                "maximum_forbidden_content": {"compact": 0},
                "strategies": {
                    "full": {"calls": ["fact"]},
                    "compact": {"calls": ["fact"]},
                },
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text(json.dumps(benchmark), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "requires forbidden_content"):
                load_benchmark(path)

    def test_zero_output_baseline_does_not_claim_a_finite_reduction(self):
        benchmark = {
            "schema_version": 1,
            "id": "empty-baseline",
            "cases": [{
                "id": "empty",
                "baseline": "empty",
                "required_evidence": ["needed"],
                "strategies": {
                    "empty": {"calls": []},
                    "candidate": {"calls": ["needed"]},
                },
            }],
        }

        report = evaluate_benchmark(benchmark)

        self.assertIsNone(
            report["strategies"]["candidate"]["byte_reduction_vs_baseline"]
        )
        self.assertIn("N/A", render_context_html(report))

    def test_html_escapes_benchmark_text_and_explains_proxy_limits(self):
        report = evaluate_benchmark(load_benchmark(EXAMPLE))
        report["benchmark_id"] = "<script>alert(1)</script>"
        rendered = render_context_html(report)

        self.assertNotIn("<script>alert(1)</script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn("They do not detect paraphrases or assess meaning", rendered)
        self.assertIn("Content-Security-Policy", rendered)

    def test_html_tables_have_accessible_headers_captions_and_scroll_regions(self):
        report = evaluate_benchmark(load_benchmark(EXAMPLE))
        rendered = render_context_html(report)

        table_count = 2 + len(report["cases"])
        row_header_count = (
            len(report["strategies"])
            + len(report["paired_case_bootstrap"]["strategies"])
            + sum(len(case["strategies"]) for case in report["cases"])
        )
        self.assertEqual(rendered.count("<caption>"), table_count)
        self.assertEqual(rendered.count('<th scope="col">'), (table_count - 1) * 10 + 6)
        self.assertEqual(rendered.count('<th scope="row">'), row_header_count)
        self.assertEqual(rendered.count('role="region"'), table_count)
        self.assertIn('role="region" aria-label="Scrollable aggregate strategy results"', rendered)
        self.assertIn(".table-wrap:focus-visible", rendered)

    def test_default_redaction_applies_to_evidence_excerpts(self):
        benchmark = {
            "schema_version": 1,
            "id": "redaction",
            "cases": [{
                "id": "email",
                "baseline": "full",
                "required_evidence": ["contact private@example.test"],
                "strategies": {
                    "full": {"calls": ["contact private@example.test"]},
                    "compact": {"calls": ["contact private@example.test"]},
                },
            }],
        }

        report = evaluate_benchmark(benchmark)
        serialized = json.dumps(report)

        self.assertNotIn("private@example.test", serialized)
        self.assertIn("[REDACTED EMAIL]", serialized)

    def test_html_escapes_forbidden_content_from_benchmark_inputs(self):
        benchmark = {
            "schema_version": 1,
            "id": "untrusted-html",
            "cases": [{
                "id": "payload",
                "baseline": "full",
                "required_evidence": ["fact"],
                "forbidden_content": ["<img src=x onerror=alert(1)>"],
                "maximum_forbidden_content": {"compact": 0},
                "strategies": {
                    "full": {"calls": ["fact <img src=x onerror=alert(1)>"]},
                    "compact": {"calls": ["fact"]},
                },
            }],
        }

        rendered = render_context_html(evaluate_benchmark(benchmark))

        self.assertNotIn("<img src=x onerror=alert(1)>", rendered)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", rendered)

    def test_cli_writes_json_and_html_and_blocks_input_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            terminal = io.StringIO()
            with contextlib.redirect_stdout(terminal):
                code = main([
                    "context-benchmark", str(EXAMPLE),
                    "--bootstrap", "100", "--seed", "9",
                    "--json-out", str(output / "report.json"),
                    "--html-out", str(output / "report.html"),
                ])
            self.assertEqual(code, 0)
            summary = json.loads(terminal.getvalue())
            self.assertEqual(summary["paired_case_bootstrap"]["seed"], 9)
            saved_report = json.loads((output / "report.json").read_text())
            self.assertIn("strategies", saved_report)
            self.assertEqual(saved_report["paired_case_bootstrap"]["draws"], 100)
            self.assertEqual(saved_report["paired_case_bootstrap"]["seed"], 9)
            self.assertIsInstance(
                saved_report["strategies"]["compact-two-calls"][
                    "estimated_unit_reduction_vs_baseline"
                ], float,
            )
            self.assertIn("Context efficiency benchmark", (output / "report.html").read_text())
            failing = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            failing["cases"][0]["strategies"]["compact-two-calls"]["calls"].pop()
            failing_path = output / "failing.json"
            failing_path.write_text(json.dumps(failing), encoding="utf-8")
            self.assertEqual(main(["context-benchmark", str(failing_path)]), 1)
            self.assertEqual(main([
                "context-benchmark", str(EXAMPLE), "--json-out", str(EXAMPLE)
            ]), 2)


if __name__ == "__main__":
    unittest.main()
