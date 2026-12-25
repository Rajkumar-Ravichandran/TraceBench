"""chroma-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.chroma_discover_import import relai_audit_from_chroma_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "chroma" / "hold-sketch.json"


class ChromaDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_segment_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_chroma_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("chroma:index_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("chroma:latency_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("chroma:drift_ceiling:") for p in patterns))