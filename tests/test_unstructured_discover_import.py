"""unstructured-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.unstructured_discover_import import relai_audit_from_unstructured_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "unstructured" / "hold-sketch.json"


class UnstructuredDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_partition_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_unstructured_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("unstructured:element_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("unstructured:table_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("unstructured:ocr_ceiling:") for p in patterns))