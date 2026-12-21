from __future__ import annotations

import unittest

from tracebench.context_benchmark import evaluate_benchmark, load_benchmark
from tracebench.need_graph import load_evidence_need_graph, score_need_graph_coverage
from tracebench.errors import InputError
from pathlib import Path

KGA_SMOKE = Path(__file__).parents[1] / "examples" / "kga-sql-context-smoke.json"


class NeedGraphTests(unittest.TestCase):
    def test_cycle_rejected(self):
        graph = {
            "schema_version": 1,
            "nodes": [
                {"id": "a", "requires": ["b"], "markers": ["x"]},
                {"id": "b", "requires": ["a"], "markers": ["y"]},
            ],
        }
        with self.assertRaises(InputError):
            load_evidence_need_graph(graph)

    def test_vertical_blocked_until_parent_markers(self):
        graph = {
            "schema_version": 1,
            "nodes": [
                {"id": "root", "requires": [], "markers": ["PartnerB"]},
                {"id": "child", "requires": ["root"], "markers": ["fcr_rate"]},
            ],
        }
        partial = score_need_graph_coverage(graph, "fcr_rate: 0.4")
        self.assertEqual(partial["satisfied_needs"], [])
        self.assertIn("child", partial["blocked_needs"])
        full = score_need_graph_coverage(graph, "PartnerB fcr_rate: 0.4")
        self.assertEqual(full["need_recall"], 1.0)

    def test_smoke_benchmark_need_gate_passes(self):
        report = evaluate_benchmark(load_benchmark(KGA_SMOKE), bootstrap_draws=100, seed=1)
        need = report["cases"][0]["strategies"]["log-dedupe"]["need_graph"]
        self.assertEqual(need["need_recall"], 1.0)
        self.assertEqual(report["gate"]["status"], "pass")


if __name__ == "__main__":
    unittest.main()