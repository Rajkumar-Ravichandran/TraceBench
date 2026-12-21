from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.context_benchmark import evaluate_benchmark
from tracebench.general_case_context_import import (
    general_cases_to_context_benchmark,
    load_general_case_jsonl,
)

SKETCH = Path(__file__).parents[1] / "examples" / "agent-eval-platform" / "tool-calling-sketch.jsonl"


class GeneralCaseContextImportTests(unittest.TestCase):
    def test_import_benchmark_passes_context_gates(self) -> None:
        cases = load_general_case_jsonl(SKETCH)
        benchmark = general_cases_to_context_benchmark(
            cases,
            benchmark_id="agent-eval-platform-sketch-v1",
        )
        report = evaluate_benchmark(benchmark)
        self.assertEqual(report["gate"]["status"], "pass")

    def test_cli_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bench.json"
            code = main([
                "general-case-context-import",
                str(SKETCH),
                "--benchmark-id",
                "sketch-v1",
                "--json-out",
                str(out),
            ])
            self.assertEqual(code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["cases"]), 2)


if __name__ == "__main__":
    unittest.main()