"""milvus-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.milvus_discover_import import relai_audit_from_milvus_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "milvus" / "hold-sketch.json"


class MilvusDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_segment_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_milvus_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("milvus:flush_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("milvus:seal_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("milvus:consistency_ceiling:") for p in patterns))