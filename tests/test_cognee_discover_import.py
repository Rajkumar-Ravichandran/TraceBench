"""cognee-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.cognee_discover_import import relai_audit_from_cognee_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "cognee" / "hold-sketch.json"


class CogneeDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_ingest_node_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_cognee_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("cognee:triple_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("cognee:embed_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("cognee:graph_drift_ceiling:") for p in patterns))