"""letta-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.letta_discover_import import relai_audit_from_letta_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "letta" / "hold-sketch.json"


class LettaDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_core_memory_block_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_letta_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("letta:block_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("letta:tool_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("letta:context_ceiling:") for p in patterns))