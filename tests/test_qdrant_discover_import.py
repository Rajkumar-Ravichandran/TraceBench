"""qdrant-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.qdrant_discover_import import relai_audit_from_qdrant_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "qdrant" / "hold-sketch.json"


class QdrantDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_payload_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_qdrant_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("qdrant:filter_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("qdrant:ef_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("qdrant:recall_ceiling:") for p in patterns))