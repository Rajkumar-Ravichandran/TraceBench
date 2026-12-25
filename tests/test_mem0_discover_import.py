"""mem0-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.mem0_discover_import import relai_audit_from_mem0_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "mem0" / "hold-sketch.json"


class Mem0DiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_memory_slot_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_mem0_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("mem0:fact_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("mem0:recall_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("mem0:staleness_ceiling:") for p in patterns))