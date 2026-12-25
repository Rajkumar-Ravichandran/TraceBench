"""docling-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.docling_discover_import import relai_audit_from_docling_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "docling" / "hold-sketch.json"


class DoclingDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_conversion_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_docling_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("docling:stage_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("docling:layout_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("docling:conversion_ceiling:") for p in patterns))