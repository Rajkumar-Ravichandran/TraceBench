"""smolagents-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.smolagents_discover_import import relai_audit_from_smolagents_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "smolagents" / "hold-sketch.json"


class SmolagentsDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_smolagents_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("smolagents:block_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("smolagents:interpreter_spike:") for p in patterns))