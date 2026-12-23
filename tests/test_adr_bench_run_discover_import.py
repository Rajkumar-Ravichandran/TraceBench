"""adr-bench-run-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.adr_bench_run_discover_import import relai_audit_from_adr_bench_run_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "adr-bench-run" / "hold-sketch.json"


class TestAdrBenchRunDiscoverImport(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_adr_bench_run_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 3)