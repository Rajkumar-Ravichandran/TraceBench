"""lightrag-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.lightrag_discover_import import relai_audit_from_lightrag_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "lightrag" / "hold-sketch.json"


class LightragDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_gap_findings(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_lightrag_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("lightrag:cluster_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("lightrag:hit_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("lightrag:graph_vector_drift_ceiling:") for p in patterns))