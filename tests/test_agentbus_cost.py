"""Regression: AgentBus-style USD attributes on frozen OTLP."""

from __future__ import annotations

import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.evaluate import load_suite, score
from tracebench.otel import load_otlp

ROOT = Path(__file__).resolve().parents[1]


class AgentBusCostTests(unittest.TestCase):
    def test_fixture_suite_passes_under_budget(self):
        suite = load_suite(ROOT / "examples/agentbus-cost-suite.json")
        traces = load_otlp(ROOT / "examples/agentbus-delegation.otlp.json")
        report = score(suite, traces)
        self.assertEqual(report["summary"]["status"], "pass")

    def test_cli_score_exits_zero(self):
        code = main(
            [
                "score",
                "--suite",
                str(ROOT / "examples/agentbus-cost-suite.json"),
                "--traces",
                str(ROOT / "examples/agentbus-delegation.otlp.json"),
            ]
        )
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()