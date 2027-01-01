from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.review_benchmark import (
    evaluate_review_benchmark,
    import_open_code_review_report,
    load_review_benchmark,
    load_review_results,
    render_review_benchmark_html,
)

EXAMPLES = Path(__file__).parents[1] / "examples" / "review-quality"


class ReviewBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.benchmark = load_review_benchmark(EXAMPLES / "benchmark.json")
        self.results = load_review_results(EXAMPLES / "results.json", self.benchmark)

    def test_example_scores_detection_false_positives_evidence_and_stability(self):
        report = evaluate_review_benchmark(self.benchmark, self.results)
        first = report["runs"][0]
        self.assertEqual(first["axes"]["general"]["true_positives"], 2)
        self.assertEqual(first["metrics"]["true_positives"], 2)
        self.assertEqual(first["metrics"]["false_positives"], 1)
        self.assertEqual(first["metrics"]["false_negatives"], 1)
        self.assertEqual(first["metrics"]["precision"], 2 / 3)
        self.assertEqual(first["metrics"]["recall"], 2 / 3)
        alpha = next(item for item in report["reviewers"] if item["reviewer"] == "reviewer-a")
        self.assertEqual(alpha["stability"]["pairs"], 1)
        self.assertEqual(alpha["stability"]["finding_jaccard"], 0.5)
        self.assertEqual(alpha["stability"]["detected_defect_jaccard"], 2 / 3)
        self.assertEqual(first["metrics"]["reviewed_file_count"], 2)
        self.assertEqual(first["metrics"]["benchmark_file_count"], 3)
        self.assertEqual(first["metrics"]["reviewed_file_coverage"], 2 / 3)
        self.assertAlmostEqual(alpha["mean"]["reviewed_file_coverage"], 5 / 6)

    def test_review_axes_score_standards_and_spec_separately(self):
        benchmark = load_review_benchmark(EXAMPLES / "axis-benchmark.json")
        results = load_review_results(EXAMPLES / "axis-results.json", benchmark)

        report = evaluate_review_benchmark(benchmark, results)

        run = report["runs"][0]
        self.assertEqual(run["metrics"]["true_positives"], 2)
        self.assertEqual(run["metrics"]["false_positives"], 1)
        self.assertEqual(run["metrics"]["false_negatives"], 0)
        self.assertEqual(
            run["axes"]["standards"],
            {
                "findings": 2,
                "defects": 1,
                "true_positives": 1,
                "false_positives": 1,
                "false_negatives": 0,
                "precision": 0.5,
                "recall": 1.0,
                "f1": 2 / 3,
                "evidence_valid_count": 1,
                "evidence_valid_rate": 1.0,
            },
        )
        self.assertEqual(run["axes"]["spec"]["precision"], 1.0)
        self.assertEqual(run["axes"]["spec"]["recall"], 1.0)
        reviewer = report["reviewers"][0]
        self.assertEqual(reviewer["mean_by_axis"]["standards"]["precision"], 0.5)
        self.assertEqual(reviewer["mean_by_axis"]["spec"]["f1"], 1.0)
        rendered = render_review_benchmark_html(report)
        self.assertIn("Run results by review axis", rendered)
        self.assertIn("standards", rendered)
        self.assertIn("spec", rendered)

    def test_missing_axis_keeps_legacy_general_matching(self):
        self.assertTrue(all(item["axis"] == "general" for item in self.benchmark["defects"]))
        self.assertTrue(
            all(
                finding["axis"] == "general"
                for run in self.results["runs"]
                for finding in run["findings"]
            )
        )

    def test_axis_without_labelled_defects_has_no_recall_or_f1(self):
        run = {
            "id": "unlabelled-axis",
            "reviewer": "r",
            "findings": [{
                "id": "architecture-finding",
                "file": "src/pricing.py",
                "start_line": 2,
                "end_line": 2,
                "category": "boundary",
                "axis": "architecture",
                "summary": "An unlabelled axis finding.",
                "evidence": [],
            }],
        }
        axis = evaluate_review_benchmark(
            self.benchmark, {"benchmark_id": self.benchmark["id"], "runs": [run]}
        )["runs"][0]["axes"]["architecture"]

        self.assertEqual(axis["false_positives"], 1)
        self.assertIsNone(axis["recall"])
        self.assertIsNone(axis["f1"])

    def test_benchmark_rejects_too_many_axes(self):
        data = json.loads((EXAMPLES / "axis-benchmark.json").read_text(encoding="utf-8"))
        first = data["defects"][0]
        data["defects"] = [
            {**first, "id": f"defect-{index}", "axis": f"axis-{index}"}
            for index in range(51)
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "at most 50 axes"):
                load_review_benchmark(path)

    def test_review_axis_must_be_a_non_empty_string(self):
        data = json.loads((EXAMPLES / "axis-benchmark.json").read_text(encoding="utf-8"))
        data["defects"][0]["axis"] = " "
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "defect 1 axis"):
                load_review_benchmark(path)

    def test_review_axis_uses_a_bounded_identifier(self):
        for axis in ("space separated", "x" * 65, "_private"):
            data = json.loads((EXAMPLES / "axis-benchmark.json").read_text(encoding="utf-8"))
            data["defects"][0]["axis"] = axis
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "benchmark.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(InputError):
                    load_review_benchmark(path)

    def test_missing_file_coverage_is_unknown_not_zero(self):
        run = {"id": "legacy", "reviewer": "r", "findings": []}
        report = evaluate_review_benchmark(
            self.benchmark, {"benchmark_id": self.benchmark["id"], "runs": [run]}
        )
        self.assertIsNone(report["runs"][0]["metrics"]["reviewed_file_coverage"])
        self.assertIsNone(report["reviewers"][0]["mean"]["reviewed_file_coverage"])

        run["reviewed_files"] = []
        report = evaluate_review_benchmark(
            self.benchmark, {"benchmark_id": self.benchmark["id"], "runs": [run]}
        )
        self.assertEqual(report["runs"][0]["metrics"]["reviewed_file_count"], 0)
        self.assertEqual(report["runs"][0]["metrics"]["reviewed_file_coverage"], 0)

    def test_open_code_review_report_import_preserves_findings_and_reported_coverage(self):
        report = {
            "status": "complete",
            "summary": {"files_reviewed": 3, "comments": 1},
            "comments": [{
                "path": "src/pricing.py",
                "start_line": 2,
                "end_line": 2,
                "category": "boundary",
                "content": "The range check cannot reject invalid values.",
                "severity": "critical",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ocr-report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            results = import_open_code_review_report(
                path, self.benchmark, reviewer="ocr/fixture", run_id="review-1"
            )

        self.assertEqual(results["runs"][0]["reported_files_reviewed"], 3)
        finding = results["runs"][0]["findings"][0]
        self.assertEqual(finding["file"], "src/pricing.py")
        self.assertEqual(finding["category"], "boundary")
        self.assertEqual(finding["evidence"], [])
        scored = evaluate_review_benchmark(self.benchmark, results)["runs"][0]
        self.assertEqual(scored["metrics"]["reviewed_file_count"], 3)
        self.assertEqual(scored["metrics"]["reviewed_file_coverage"], 1)
        self.assertEqual(scored["metrics"]["evidence_valid_rate"], 0)

    def test_open_code_review_import_preserves_time_and_token_measurements(self):
        report = {
            "status": "complete",
            "summary": {
                "files_reviewed": 3,
                "elapsed": "1m2.5s",
                "input_tokens": 1200,
                "output_tokens": 80,
                "total_tokens": 1280,
                "cache_read_tokens": 500,
                "cache_write_tokens": 20,
            },
            "comments": [],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ocr-report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            results = import_open_code_review_report(
                path, self.benchmark, reviewer="ocr/fixture", run_id="measured"
            )

        self.assertEqual(
            results["runs"][0]["measurements"],
            {
                "duration_seconds": 62.5,
                "input_tokens": 1200,
                "output_tokens": 80,
                "total_tokens": 1280,
                "cache_read_tokens": 500,
                "cache_write_tokens": 20,
            },
        )
        scored = evaluate_review_benchmark(self.benchmark, results)
        metrics = scored["runs"][0]["metrics"]["measurements"]
        self.assertEqual(metrics["duration_seconds"], 62.5)
        self.assertEqual(metrics["total_tokens"], 1280)
        means = scored["reviewers"][0]["measurement_means"]
        self.assertEqual(means["duration_seconds"], {"mean": 62.5, "measured_runs": 1})
        self.assertEqual(means["total_tokens"], {"mean": 1280, "measured_runs": 1})
        rendered = render_review_benchmark_html(scored)
        self.assertIn("Mean seconds", rendered)
        self.assertIn("Input tokens", rendered)
        self.assertIn("Cache read tokens", rendered)
        self.assertIn("1,280", rendered)
        self.assertIn("500", rendered)

    def test_open_code_review_short_elapsed_values_are_preserved(self):
        for elapsed, expected in (
            ("250us", 0.00025),
            ("250µs", 0.00025),
            ("250μs", 0.00025),
            ("250ns", 0.00000025),
        ):
            report = {
                "status": "complete",
                "summary": {"files_reviewed": 3, "elapsed": elapsed},
                "comments": [],
            }
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "ocr-report.json"
                path.write_text(json.dumps(report), encoding="utf-8")
                results = import_open_code_review_report(
                    path, self.benchmark, reviewer="ocr/fixture", run_id="short-duration"
                )
            self.assertAlmostEqual(
                results["runs"][0]["measurements"]["duration_seconds"], expected
            )

    def test_html_reviewer_means_include_every_token_measurement(self):
        measured = {
            "id": "measured",
            "reviewer": "same-reviewer",
            "reported_files_reviewed": 1,
            "findings": [],
            "measurements": {
                "input_tokens": 1200,
                "output_tokens": 80,
                "total_tokens": 1280,
                "cache_read_tokens": 500,
                "cache_write_tokens": 20,
            },
        }
        unmeasured = {
            "id": "unmeasured",
            "reviewer": "same-reviewer",
            "reported_files_reviewed": 1,
            "findings": [],
        }
        report = evaluate_review_benchmark(
            self.benchmark,
            {"benchmark_id": self.benchmark["id"], "runs": [measured, unmeasured]},
        )

        means = report["reviewers"][0]["measurement_means"]
        self.assertEqual(means["input_tokens"], {"mean": 1200, "measured_runs": 1})
        self.assertEqual(means["output_tokens"], {"mean": 80, "measured_runs": 1})
        self.assertEqual(means["total_tokens"], {"mean": 1280, "measured_runs": 1})
        self.assertEqual(means["cache_read_tokens"], {"mean": 500, "measured_runs": 1})
        self.assertEqual(means["cache_write_tokens"], {"mean": 20, "measured_runs": 1})

        rendered = render_review_benchmark_html(report)

        for label in (
            "Mean input tokens (measured runs)",
            "Mean output tokens (measured runs)",
            "Mean total tokens (measured runs)",
            "Mean cache read tokens (measured runs)",
            "Mean cache write tokens (measured runs)",
        ):
            self.assertIn(label, rendered)
        for value in ("1,200 (1)", "80 (1)", "1,280 (1)", "500 (1)", "20 (1)"):
            self.assertIn(value, rendered)

    def test_review_measurements_reject_invalid_values(self):
        invalid_measurements = (
            ({"input_tokens": True}, "input_tokens"),
            ({"total_tokens": -1}, "total_tokens"),
            ({"duration_seconds": float("nan")}, "duration_seconds"),
            ({"duration_seconds": "1s2m"}, "descending"),
            ({"unknown": 1}, "unknown measurement"),
        )
        for measurements, message in invalid_measurements:
            value = {
                "schema_version": 1,
                "benchmark_id": self.benchmark["id"],
                "runs": [{
                    "id": "invalid-measurement",
                    "reviewer": "reviewer",
                    "findings": [],
                    "measurements": measurements,
                }],
            }
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "results.json"
                path.write_text(json.dumps(value), encoding="utf-8")
                with (
                    self.subTest(measurements=measurements),
                    self.assertRaisesRegex(InputError, message),
                ):
                    load_review_results(path, self.benchmark)

    def test_missing_review_measurements_stay_unknown_in_reviewer_means(self):
        first = {
            "id": "measured",
            "reviewer": "same-reviewer",
            "reported_files_reviewed": 1,
            "findings": [],
            "measurements": {"total_tokens": 500},
        }
        second = {
            "id": "unmeasured",
            "reviewer": "same-reviewer",
            "reported_files_reviewed": 1,
            "findings": [],
        }
        report = evaluate_review_benchmark(
            self.benchmark,
            {"benchmark_id": self.benchmark["id"], "runs": [first, second]},
        )
        mean = report["reviewers"][0]["measurement_means"]["total_tokens"]
        self.assertEqual(mean, {"mean": 500, "measured_runs": 1})

    def test_html_renderer_keeps_support_for_older_scored_reports(self):
        report = evaluate_review_benchmark(self.benchmark, self.results)
        for reviewer in report["reviewers"]:
            reviewer.pop("measurement_means")
        for run in report["runs"]:
            run["metrics"].pop("measurements")

        rendered = render_review_benchmark_html(report)

        self.assertIn("Mean seconds (measured runs)", rendered)
        self.assertIn("— (0)", rendered)
        self.assertIn("Cache write tokens", rendered)

    def test_open_code_review_report_rejects_incomplete_and_out_of_scope_data(self):
        base = {
            "status": "complete",
            "summary": {"files_reviewed": 3},
            "comments": [{
                "path": "src/missing.py",
                "start_line": 1,
                "end_line": 1,
                "content": "An issue.",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ocr-report.json"
            for report, message in (
                ({**base, "status": "partial"}, "status"),
                (base, "unknown file"),
                ({**base, "summary": {"files_reviewed": True}}, "files_reviewed"),
                ({**base, "summary": {"files_reviewed": 3, "budget_exceeded": True}}, "budget"),
                ({**base, "tool_calls": {"failure_by_tool": {"code_comment": 1}}}, "failed"),
                ({**base, "manifest": {"coverage": {"failed": 1}}}, "incomplete"),
            ):
                path.write_text(json.dumps(report), encoding="utf-8")
                with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                    import_open_code_review_report(
                        path, self.benchmark, reviewer="ocr", run_id="review-1"
                    )

    def test_cli_imports_open_code_review_json_to_canonical_results(self):
        report = {
            "status": "success",
            "summary": {"files_reviewed": 3, "elapsed": "3s", "total_tokens": 77},
            "comments": [{
                "path": "src/pricing.py",
                "start_line": 2,
                "end_line": 2,
                "category": "boundary",
                "content": "The invalid-range condition cannot be true.",
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "ocr.json"
            results_path = Path(directory) / "results.json"
            score_path = Path(directory) / "score.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            code = main([
                "review-import-ocr",
                str(EXAMPLES / "benchmark.json"),
                str(report_path),
                "--reviewer", "ocr/test-model",
                "--run-id", "one",
                "--out", str(results_path),
            ])
            results = load_review_results(results_path, self.benchmark)
            score_code = main([
                "review-benchmark",
                str(EXAMPLES / "benchmark.json"),
                str(results_path),
                "--json-out", str(score_path),
            ])
            score = json.loads(score_path.read_text(encoding="utf-8"))

        self.assertEqual(code, 0)
        self.assertEqual(score_code, 0)
        self.assertEqual(results["runs"][0]["reported_files_reviewed"], 3)
        self.assertEqual(results["runs"][0]["measurements"], {
            "duration_seconds": 3.0,
            "total_tokens": 77,
        })
        self.assertEqual(len(results["runs"][0]["findings"]), 1)
        self.assertEqual(score["runs"][0]["metrics"]["reviewed_file_coverage"], 1)
        self.assertEqual(score["runs"][0]["metrics"]["measurements"]["total_tokens"], 77)

    def test_reviewed_files_reject_unknown_and_duplicate_paths(self):
        for reviewed_files, message in (
            (["src/missing.py"], "unknown file"),
            (["src/pricing.py", "src/pricing.py"], "duplicate file"),
        ):
            value = {
                "schema_version": 1,
                "benchmark_id": self.benchmark["id"],
                "runs": [{
                    "id": "invalid-coverage",
                    "reviewer": "r",
                    "reviewed_files": reviewed_files,
                    "findings": [],
                }],
            }
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "results.json"
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaisesRegex(InputError, message):
                    load_review_results(path, self.benchmark)

    def test_reviewed_files_must_include_each_file_with_a_reported_finding(self):
        finding = self.results["runs"][0]["findings"][0]
        reviewed_files = [path for path in self.benchmark["files"] if path != finding["file"]]
        value = {
            "schema_version": 1,
            "benchmark_id": self.benchmark["id"],
            "runs": [{
                "id": "contradictory-coverage",
                "reviewer": "r",
                "reviewed_files": reviewed_files,
                "findings": [finding],
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "reported finding"):
                load_review_results(path, self.benchmark)

    def test_correct_match_with_wrong_evidence_counts_as_detection_but_evidence_fails(self):
        run = self.results["runs"][1]
        report = evaluate_review_benchmark(self.benchmark, {"benchmark_id": self.benchmark["id"], "runs": [run]})
        network = next(match for match in report["runs"][0]["matches"]
                       if match["defect_id"] == "request-timeout")
        self.assertFalse(network["evidence_valid"])
        self.assertEqual(report["runs"][0]["metrics"]["true_positives"], 3)
        self.assertEqual(report["runs"][0]["metrics"]["evidence_valid_rate"], 2 / 3)

    def test_duplicate_findings_cannot_increase_recall(self):
        run = {
            "id": "duplicate",
            "reviewer": "r",
            "findings": [
                {"id": "a", "file": "src/pricing.py", "start_line": 2, "end_line": 2,
                 "category": "boundary", "summary": "duplicate finding a", "evidence": []},
                {"id": "b", "file": "src/pricing.py", "start_line": 2, "end_line": 2,
                 "category": "boundary", "summary": "duplicate finding b", "evidence": []},
            ],
        }
        report = evaluate_review_benchmark(self.benchmark, {"benchmark_id": self.benchmark["id"], "runs": [run]})
        metrics = report["runs"][0]["metrics"]
        self.assertEqual(metrics["true_positives"], 1)
        self.assertEqual(metrics["false_positives"], 1)

    def test_matching_uses_both_defects_when_one_finding_has_two_possible_matches(self):
        benchmark = dict(self.benchmark)
        benchmark["defects"] = [
            *self.benchmark["defects"],
            {"id": "discount-raise", "file": "src/pricing.py", "start_line": 3,
             "end_line": 3, "category": "boundary", "evidence_lines": [3]},
        ]
        run = {
            "id": "ambiguous", "reviewer": "r",
            "findings": [
                {"id": "broad", "file": "src/pricing.py", "start_line": 2,
                 "end_line": 3, "category": "boundary", "summary": "broad range", "evidence": []},
                {"id": "specific", "file": "src/pricing.py", "start_line": 2,
                 "end_line": 2, "category": "boundary", "summary": "specific range", "evidence": []},
            ],
        }
        report = evaluate_review_benchmark(
            benchmark, {"benchmark_id": benchmark["id"], "runs": [run]}
        )
        self.assertEqual(report["runs"][0]["metrics"]["true_positives"], 2)

    def test_matching_prefers_valid_evidence_when_cardinality_is_equal(self):
        benchmark = {
            "id": "two-lines",
            "files": {"src/example.py": {"lines": ["first issue", "between", "second issue"]}},
            "defects": [
                {"id": "first", "file": "src/example.py", "start_line": 1,
                 "end_line": 1, "category": "logic", "evidence_lines": [1]},
                {"id": "second", "file": "src/example.py", "start_line": 3,
                 "end_line": 3, "category": "logic", "evidence_lines": [3]},
            ],
        }
        findings = [
            {"id": "a", "file": "src/example.py", "start_line": 1, "end_line": 3,
             "category": "logic", "summary": "claim one", "evidence": [
                 {"line": 1, "quote": "first issue"}]},
            {"id": "b", "file": "src/example.py", "start_line": 1, "end_line": 3,
             "category": "logic", "summary": "claim two", "evidence": [
                 {"line": 3, "quote": "second issue"}]},
        ]
        report = evaluate_review_benchmark(
            benchmark,
            {"benchmark_id": "two-lines", "runs": [
                {"id": "run", "reviewer": "r", "findings": findings}
            ]},
        )
        self.assertEqual(report["runs"][0]["metrics"]["true_positives"], 2)
        self.assertEqual(report["runs"][0]["metrics"]["evidence_valid_count"], 2)

    def test_finding_category_and_location_must_match(self):
        run = {
            "id": "wrong", "reviewer": "r",
            "findings": [{"id": "f", "file": "src/pricing.py", "start_line": 4,
                          "end_line": 4, "category": "boundary", "summary": "wrong location",
                          "evidence": []}],
        }
        metrics = evaluate_review_benchmark(
            self.benchmark, {"benchmark_id": self.benchmark["id"], "runs": [run]}
        )["runs"][0]["metrics"]
        self.assertEqual(metrics["true_positives"], 0)
        self.assertEqual(metrics["false_positives"], 1)

    def test_reordered_runs_and_findings_produce_identical_scores(self):
        original = evaluate_review_benchmark(self.benchmark, self.results)
        reordered = dict(self.results)
        reordered["runs"] = list(reversed(self.results["runs"]))
        reordered["runs"][0] = {**reordered["runs"][0],
                                "findings": list(reversed(reordered["runs"][0]["findings"]))}
        self.assertEqual(original, evaluate_review_benchmark(self.benchmark, reordered))

    def test_changed_claim_at_same_location_reduces_finding_stability(self):
        results = {"benchmark_id": self.benchmark["id"], "runs": [
            {"id": "one", "reviewer": "r", "findings": [{
                "id": "a", "file": "src/pricing.py", "start_line": 2, "end_line": 2,
                "category": "boundary", "summary": "The condition can never be true.",
                "evidence": [],
            }]},
            {"id": "two", "reviewer": "r", "findings": [{
                "id": "b", "file": "src/pricing.py", "start_line": 2, "end_line": 2,
                "category": "boundary", "summary": "This code may have a minor style issue.",
                "evidence": [],
            }]},
        ]}
        report = evaluate_review_benchmark(self.benchmark, results)
        self.assertEqual(report["reviewers"][0]["stability"]["finding_jaccard"], 0.0)
        self.assertNotIn("finding_signatures", json.dumps(report))

    def test_no_findings_counts_all_defects_as_missed(self):
        run = {"id": "empty", "reviewer": "r", "findings": []}
        metrics = evaluate_review_benchmark(
            self.benchmark, {"benchmark_id": self.benchmark["id"], "runs": [run]}
        )["runs"][0]["metrics"]
        self.assertEqual(metrics["recall"], 0.0)
        self.assertEqual(metrics["false_negatives"], 3)

    def test_unknown_source_path_is_rejected(self):
        results = json.loads((EXAMPLES / "results.json").read_text(encoding="utf-8"))
        results["runs"][0]["findings"][0]["file"] = "src/missing.py"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            path.write_text(json.dumps(results), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "unknown file"):
                load_review_results(path, self.benchmark)

    def test_duplicate_finding_id_is_rejected(self):
        results = json.loads((EXAMPLES / "results.json").read_text(encoding="utf-8"))
        results["runs"][0]["findings"][1]["id"] = results["runs"][0]["findings"][0]["id"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            path.write_text(json.dumps(results), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate finding id"):
                load_review_results(path, self.benchmark)

    def test_invalid_line_range_is_rejected(self):
        results = json.loads((EXAMPLES / "results.json").read_text(encoding="utf-8"))
        results["runs"][0]["findings"][0]["end_line"] = 99
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            path.write_text(json.dumps(results), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "valid 1-based line range"):
                load_review_results(path, self.benchmark)

    def test_unsafe_source_path_is_rejected(self):
        data = json.loads((EXAMPLES / "benchmark.json").read_text(encoding="utf-8"))
        data["files"][0]["path"] = "../private.py"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(InputError, "safe repository-relative"):
                load_review_benchmark(path)

    def test_duplicate_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark.json"
            path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            with self.assertRaisesRegex(InputError, "duplicate JSON key"):
                load_review_benchmark(path)

    def test_html_is_escaped_and_does_not_include_source_or_quotes(self):
        report = evaluate_review_benchmark(self.benchmark, self.results)
        report["reviewers"][0]["reviewer"] = "reviewer@example.com<script>alert(1)</script>"
        rendered = render_review_benchmark_html(report)
        self.assertNotIn("reviewer@example.com", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("<script>alert(1)</script>", rendered)
        self.assertNotIn("rate &lt; 0 and rate &gt; 1", rendered)
        self.assertNotIn("src/pricing.py", rendered)

    def test_html_tables_use_keyboard_reachable_horizontal_scroll_regions(self):
        rendered = render_review_benchmark_html(
            evaluate_review_benchmark(self.benchmark, self.results)
        )

        self.assertEqual(rendered.count('class="table-scroll"'), 3)
        self.assertEqual(rendered.count('class="scroll-hint"'), 3)
        self.assertEqual(rendered.count('role="region"'), 3)
        self.assertEqual(rendered.count('tabindex="0"'), 3)
        self.assertIn("overflow-x:auto", rendered)

    def test_cli_writes_json_and_html_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            json_out = Path(directory) / "report.json"
            html_out = Path(directory) / "report.html"
            code = main([
                "review-benchmark", str(EXAMPLES / "benchmark.json"),
                str(EXAMPLES / "results.json"), "--json-out", str(json_out),
                "--html-out", str(html_out),
            ])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(json_out.read_text())["benchmark_id"],
                             "synthetic-review-fixture-v1")
            self.assertIn("Reviewer means", html_out.read_text())
            self.assertIn("Reported file coverage", html_out.read_text())

    def test_cli_redacts_reviewer_email_from_stdout(self):
        results = json.loads((EXAMPLES / "results.json").read_text(encoding="utf-8"))
        results["runs"][0]["reviewer"] = "reviewer@example.com"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results.json"
            path.write_text(json.dumps(results), encoding="utf-8")
            captured = io.StringIO()
            with redirect_stdout(captured):
                code = main([
                    "review-benchmark", str(EXAMPLES / "benchmark.json"), str(path)
                ])
        self.assertEqual(code, 0)
        self.assertNotIn("reviewer@example.com", captured.getvalue())
        self.assertIn("[REDACTED EMAIL]", captured.getvalue())


if __name__ == "__main__":
    unittest.main()
