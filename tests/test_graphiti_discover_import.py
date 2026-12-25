"""graphiti-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.graphiti_discover_import import relai_audit_from_graphiti_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "graphiti" / "hold-sketch.json"


class GraphitiDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_episode_entity_merge_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_graphiti_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("graphiti:entity_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("graphiti:edge_churn_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("graphiti:temporal_conflict_ceiling:") for p in patterns))