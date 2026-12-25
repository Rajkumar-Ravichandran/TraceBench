"""lancedb-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.lancedb_discover_import import relai_audit_from_lancedb_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "lancedb" / "hold-sketch.json"


class LancedbDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fragment_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_lancedb_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("lancedb:compaction_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("lancedb:index_gap:") for p in patterns))
        self.assertTrue(any(p.startswith("lancedb:staleness_ceiling:") for p in patterns))