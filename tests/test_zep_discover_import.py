"""zep-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.zep_discover_import import relai_audit_from_zep_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "zep" / "hold-sketch.json"


class ZepDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_session_episode_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_zep_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("zep:fact_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("zep:edge_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("zep:temporal_drift_ceiling:") for p in patterns))