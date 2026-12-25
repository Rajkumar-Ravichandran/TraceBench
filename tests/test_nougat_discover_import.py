"""nougat-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.nougat_discover_import import relai_audit_from_nougat_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "nougat" / "hold-sketch.json"


class NougatDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_hold_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_nougat_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("nougat:decode_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("nougat:equation_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("nougat:block_ceiling:") for p in patterns))