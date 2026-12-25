"""rag-anything-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.rag_anything_discover_import import relai_audit_from_rag_anything_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "rag-anything" / "hold-sketch.json"


class RagAnythingDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_rag_anything_summary(report)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertTrue(any(p.startswith("rag_anything:modality_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("rag_anything:cross_modal_miss:") for p in patterns))
        self.assertTrue(any(p.startswith("rag_anything:fusion_ceiling:") for p in patterns))
        self.assertEqual(audit["gate_status"], "fail")


if __name__ == "__main__":
    unittest.main()