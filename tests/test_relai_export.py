from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.context_benchmark import evaluate_benchmark, load_benchmark
from tracebench.relai_export import export_relai_trace_audit

KGA_SMOKE = Path(__file__).parents[1] / "examples" / "kga-sql-context-smoke.json"
CONTEXT_EXAMPLE = Path(__file__).parents[1] / "examples" / "context-benchmark.json"


class RelaiExportTests(unittest.TestCase):
    def test_smoke_pass_produces_compact_audit(self):
        benchmark = load_benchmark(KGA_SMOKE)
        report = evaluate_benchmark(benchmark, bootstrap_draws=100, seed=1)
        audit = export_relai_trace_audit(report, benchmark)
        self.assertEqual(audit["schema_version"], 1)
        self.assertEqual(audit["gate_status"], "pass")
        self.assertEqual(audit["benchmark_id"], benchmark["id"])
        self.assertLessEqual(len(audit["findings"]), 24)
        for finding in audit["findings"]:
            for excerpt in finding["excerpts"]:
                self.assertLessEqual(len(excerpt["redacted_text"]), 241)

    def test_example_benchmark_includes_contrast_findings(self):
        benchmark = load_benchmark(CONTEXT_EXAMPLE)
        report = evaluate_benchmark(benchmark, bootstrap_draws=100, seed=1)
        audit = export_relai_trace_audit(report, benchmark)
        self.assertEqual(report["gate"]["status"], "pass")
        kinds = {item["kind"] for item in audit["findings"]}
        self.assertIn("contrast", kinds)

    def test_cli_writes_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit.json"
            exit_code = main([
                "context-relai-export",
                str(KGA_SMOKE),
                "--json-out",
                str(out),
                "--bootstrap",
                "100",
            ])
            self.assertEqual(exit_code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["producer"], "tracebench.context-relai-export")


if __name__ == "__main__":
    unittest.main()