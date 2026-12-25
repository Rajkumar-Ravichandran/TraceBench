"""lmdeploy-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.lmdeploy_discover_import import relai_audit_from_lmdeploy_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "lmdeploy" / "hold-sketch.json"


class LmdeployDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_pipeline_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_lmdeploy_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("lmdeploy:stage_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("lmdeploy:slot_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("lmdeploy:latency_ceiling:") for p in patterns))