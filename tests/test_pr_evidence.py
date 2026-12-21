from __future__ import annotations

import unittest
from pathlib import Path

from tracebench.context_benchmark import evaluate_benchmark, load_benchmark
from tracebench.pr_evidence import render_context_validation_markdown

EXAMPLE = Path(__file__).parents[1] / "examples" / "context-benchmark.json"
KGA_SMOKE = Path(__file__).parents[1] / "examples" / "kga-sql-context-smoke.json"


class PrEvidenceTests(unittest.TestCase):
    def test_markdown_includes_gate_and_strategies(self) -> None:
        report = evaluate_benchmark(load_benchmark(EXAMPLE))
        markdown = render_context_validation_markdown(report)
        self.assertIn("TraceBench context validation", markdown)
        self.assertIn(report["benchmark_id"], markdown)
        self.assertIn("macro evidence recall", markdown)
        self.assertIn("tracebench-context-evidence", markdown)

    def test_kga_smoke_fixture_renders_pass(self) -> None:
        report = evaluate_benchmark(load_benchmark(KGA_SMOKE))
        markdown = render_context_validation_markdown(report)
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertIn("agent-strace validation tier**: `present`", markdown)


if __name__ == "__main__":
    unittest.main()