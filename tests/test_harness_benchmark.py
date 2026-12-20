from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.harness_benchmark import (
    evaluate_harness_benchmark,
    load_harness_benchmark,
    render_harness_html,
)

EXAMPLE = Path(__file__).parents[1] / "examples" / "harness-benchmark.json"


class HarnessBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.benchmark = load_harness_benchmark(EXAMPLE)

    def test_equal_task_weight_and_paired_effects(self) -> None:
        report = evaluate_harness_benchmark(
            self.benchmark, bootstrap_draws=200, seed=13
        )
        self.assertEqual(
            report["strategies"]["preset-harness"]["success_rate"], 66.666667
        )
        self.assertEqual(
            report["strategies"]["lean-harness"]["success_rate"], 83.333333
        )
        self.assertAlmostEqual(
            report["paired_effects"]["success_rate"]["candidate_minus_baseline"],
            16.666666,
            places=5,
        )
        self.assertLess(
            report["paired_effects"]["cost_usd"]["candidate_minus_baseline"], 0
        )
        self.assertEqual(report["uncertainty"]["draws"], 200)
        self.assertEqual(report["uncertainty"]["seed"], 13)
        self.assertEqual(report["uncertainty"]["paired_trials"], 6)

    def test_bootstrap_is_deterministic_and_intervals_cover_estimate(self) -> None:
        first = evaluate_harness_benchmark(self.benchmark, bootstrap_draws=300, seed=7)
        second = evaluate_harness_benchmark(self.benchmark, bootstrap_draws=300, seed=7)
        self.assertEqual(first, second)
        for effect in first["paired_effects"].values():
            self.assertLessEqual(effect["lower_95"], effect["upper_95"])

    def test_html_escapes_user_controlled_labels(self) -> None:
        benchmark = json.loads(json.dumps(self.benchmark))
        benchmark["id"] = "<img src=x onerror=alert(1)>"
        benchmark["candidate"] = "<script>alert(1)</script>"
        for task in benchmark["tasks"]:
            for trial in task["trials"]:
                trial[benchmark["candidate"]] = trial.pop("lean-harness")
        rendered = render_harness_html(
            evaluate_harness_benchmark(benchmark, bootstrap_draws=100)
        )
        self.assertNotIn("<script>alert(1)</script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)

    def test_rejects_unpaired_or_duplicate_trials_and_invalid_numbers(self) -> None:
        cases = []
        missing_candidate = json.loads(json.dumps(self.benchmark))
        missing_candidate["tasks"][0]["trials"][0].pop("lean-harness")
        cases.append(missing_candidate)
        duplicate = json.loads(json.dumps(self.benchmark))
        duplicate["tasks"][0]["trials"][1]["replicate_id"] = "block-1"
        cases.append(duplicate)
        boolean_cost = json.loads(json.dumps(self.benchmark))
        boolean_cost["tasks"][0]["trials"][0]["preset-harness"]["cost_usd"] = True
        cases.append(boolean_cost)
        negative_duration = json.loads(json.dumps(self.benchmark))
        negative_duration["tasks"][0]["trials"][0]["lean-harness"][
            "duration_seconds"
        ] = -1
        cases.append(negative_duration)
        enormous_cost = json.loads(json.dumps(self.benchmark))
        enormous_cost["tasks"][0]["trials"][0]["preset-harness"]["cost_usd"] = 10**1000
        cases.append(enormous_cost)
        for benchmark in cases:
            with self.subTest(benchmark=benchmark), self.assertRaises(InputError):
                evaluate_harness_benchmark(benchmark)

    def test_redacts_sensitive_label_text_in_report(self) -> None:
        benchmark = json.loads(json.dumps(self.benchmark))
        benchmark["model"] = "user@example.com"
        report = evaluate_harness_benchmark(benchmark, bootstrap_draws=100)
        self.assertNotIn("user@example.com", json.dumps(report))

    def test_loader_rejects_duplicate_json_keys_and_bad_nesting(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            with self.assertRaises(InputError):
                load_harness_benchmark(path)
            path.write_text("[" * 130 + "0" + "]" * 130, encoding="utf-8")
            with self.assertRaises(InputError):
                load_harness_benchmark(path)

    def test_cli_writes_json_and_html_and_blocks_input_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main(
                    [
                        "harness-benchmark",
                        str(EXAMPLE),
                        "--bootstrap",
                        "100",
                        "--seed",
                        "9",
                        "--json-out",
                        str(root / "report.json"),
                        "--html-out",
                        str(root / "report.html"),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn(
                '"benchmark_id": "offline-harness-pair-v1"', output.getvalue()
            )
            report = json.loads((root / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["uncertainty"]["draws"], 100)
            self.assertIn(
                "Paired harness benchmark",
                (root / "report.html").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                main(["harness-benchmark", str(EXAMPLE), "--json-out", str(EXAMPLE)]), 2
            )


if __name__ == "__main__":
    unittest.main()
