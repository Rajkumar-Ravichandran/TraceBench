from __future__ import annotations

import copy
import unittest
from pathlib import Path

from tracebench.harness_benchmark import (
    evaluate_harness_benchmark,
    load_harness_benchmark,
    render_harness_html,
)

FIXTURE = Path(__file__).parents[1] / "examples" / "harness-benchmark.json"


class PassCubedHarnessTests(unittest.TestCase):
    def test_pass_cubed_disabled_when_only_two_trials(self):
        benchmark = load_harness_benchmark(FIXTURE)
        report = evaluate_harness_benchmark(benchmark, bootstrap_draws=100, seed=0)
        self.assertFalse(report["pass_cubed"]["enabled"])
        self.assertIn("requires at least 3", report["pass_cubed"]["reason"])
        self.assertIn("Not available", render_harness_html(report))

    def test_pass_cubed_enabled_with_three_trials(self):
        benchmark = load_harness_benchmark(FIXTURE)
        extra = copy.deepcopy(benchmark["tasks"][0]["trials"][0])
        extra["replicate_id"] = "block-3"
        for task in benchmark["tasks"]:
            task["trials"].append(copy.deepcopy(extra))
        report = evaluate_harness_benchmark(benchmark, bootstrap_draws=100, seed=0)
        repeated = evaluate_harness_benchmark(
            benchmark, bootstrap_draws=100, seed=0
        )
        block = report["pass_cubed"]
        self.assertTrue(block["enabled"])
        self.assertEqual(block["trials_per_task"], 3)
        self.assertIn("rates", block)
        self.assertEqual(block, repeated["pass_cubed"])
        self.assertAlmostEqual(block["rates"]["preset-harness"], 33.333333)
        self.assertAlmostEqual(block["rates"]["lean-harness"], 66.666667)
        effect = block["uncertainty"]["candidate_minus_baseline"]
        self.assertEqual(effect["estimate"], 33.333333)
        self.assertLessEqual(effect["lower_95"], effect["estimate"])
        self.assertGreaterEqual(effect["upper_95"], effect["estimate"])
        self.assertEqual(block["uncertainty"]["draws"], 100)
        self.assertIn("resample task outcomes", block["uncertainty"]["method"])
        html = render_harness_html(report)
        self.assertIn("Pass³ robustness", html)
        self.assertIn("paired task-bootstrap percentile interval", html)

    def test_harness_name_cannot_overwrite_paired_interval(self):
        benchmark = load_harness_benchmark(FIXTURE)
        baseline = benchmark["baseline"]
        benchmark["baseline"] = "candidate_minus_baseline"
        for task in benchmark["tasks"]:
            for trial in task["trials"]:
                trial[benchmark["baseline"]] = trial.pop(baseline)
        extra = copy.deepcopy(benchmark["tasks"][0]["trials"][0])
        extra["replicate_id"] = "block-3"
        for task in benchmark["tasks"]:
            task["trials"].append(copy.deepcopy(extra))

        report = evaluate_harness_benchmark(benchmark, bootstrap_draws=100, seed=0)

        uncertainty = report["pass_cubed"]["uncertainty"]
        self.assertIn("candidate_minus_baseline", uncertainty["rates"])
        self.assertAlmostEqual(
            uncertainty["candidate_minus_baseline"]["estimate"],
            report["pass_cubed"]["rates"]["lean-harness"]
            - report["pass_cubed"]["rates"]["candidate_minus_baseline"],
            places=5,
        )


if __name__ == "__main__":
    unittest.main()
