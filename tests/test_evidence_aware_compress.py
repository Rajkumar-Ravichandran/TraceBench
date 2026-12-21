"""Tests for evidence-aware log compression helpers."""

import unittest

from tracebench.evidence_aware_compress import (
    augment_benchmark_with_log_dedupe,
    dedupe_consecutive_lines,
    normalize_tool_output,
    to_log_dedupe_calls,
)
from tracebench.context_benchmark import evaluate_benchmark, load_benchmark
from pathlib import Path


class EvidenceAwareCompressTests(unittest.TestCase):
    def test_dedupe_consecutive_lines(self) -> None:
        raw = "a\na\nb\nc\nc\n"
        self.assertEqual(dedupe_consecutive_lines(raw), "a\nb\nc")

    def test_normalize_collapses_semicolon_repeats(self) -> None:
        raw = "x; x; x; y"
        self.assertIn("x; y", normalize_tool_output(raw))

    def test_to_log_dedupe_keeps_evidence(self) -> None:
        full = (
            "Noise line\n"
            "refund window: 30 days\n"
            "Noise line\n"
            "proof of purchase is required\n"
        )
        calls = to_log_dedupe_calls(full, ["refund window: 30 days", "proof of purchase is required"])
        joined = "\n".join(calls)
        self.assertIn("refund window: 30 days", joined)
        self.assertIn("proof of purchase is required", joined)

    def test_augment_benchmark_passes_evidence_gates(self) -> None:
        path = Path(__file__).resolve().parents[1] / "examples" / "context-benchmark.json"
        base = load_benchmark(path)
        augmented = augment_benchmark_with_log_dedupe(base)
        report = evaluate_benchmark(augmented)
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertIn("log-dedupe", report["strategies"])

    def test_kga_export_smoke_fixture_passes(self) -> None:
        path = Path(__file__).resolve().parents[1] / "examples" / "kga-sql-context-smoke.json"
        report = evaluate_benchmark(load_benchmark(path))
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertEqual(report["benchmark_id"], "kga-sql-context-smoke-v1")


if __name__ == "__main__":
    unittest.main()