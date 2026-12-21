from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.harness_benchmark import evaluate_harness_benchmark, validate_harness_benchmark
from tracebench.harbor_paired_import import harbor_paired_to_harness_benchmark

SKETCH = Path(__file__).parents[1] / "examples" / "harbor" / "websitebench-paired-sketch.json"


class HarborPairedImportTests(unittest.TestCase):
    def test_sketch_converts_and_evaluates(self):
        export = json.loads(SKETCH.read_text(encoding="utf-8"))
        harness = validate_harness_benchmark(harbor_paired_to_harness_benchmark(export))
        report = evaluate_harness_benchmark(harness, bootstrap_draws=200, seed=7)
        self.assertEqual(harness["id"], "websitebench-paired-sketch-v1")
        self.assertIn("paired_effects", report)

    def test_cli_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "harness.json"
            code = main([
                "harness-import-harbor-paired",
                str(SKETCH),
                "--json-out",
                str(out),
            ])
            self.assertEqual(code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["baseline"], "preset-browser-agent")


if __name__ == "__main__":
    unittest.main()