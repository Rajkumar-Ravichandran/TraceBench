from __future__ import annotations

import copy
import unittest

from tracebench.harness_benchmark import evaluate_harness_benchmark, load_harness_benchmark
from pathlib import Path

FIXTURE = Path(__file__).parents[1] / "examples" / "harness-benchmark.json"


class PassCubedHarnessTests(unittest.TestCase):
    def test_pass_cubed_disabled_when_only_two_trials(self):
        benchmark = load_harness_benchmark(FIXTURE)
        report = evaluate_harness_benchmark(benchmark, bootstrap_draws=100, seed=0)
        self.assertFalse(report["pass_cubed"]["enabled"])

    def test_pass_cubed_enabled_with_three_trials(self):
        benchmark = load_harness_benchmark(FIXTURE)
        extra = copy.deepcopy(benchmark["tasks"][0]["trials"][0])
        extra["replicate_id"] = "block-3"
        for task in benchmark["tasks"]:
            task["trials"].append(copy.deepcopy(extra))
        report = evaluate_harness_benchmark(benchmark, bootstrap_draws=100, seed=0)
        block = report["pass_cubed"]
        self.assertTrue(block["enabled"])
        self.assertEqual(block["trials_per_task"], 3)
        self.assertIn("rates", block)


if __name__ == "__main__":
    unittest.main()