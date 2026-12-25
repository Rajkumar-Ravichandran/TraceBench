"""blaxel-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.blaxel_discover_import import relai_audit_from_blaxel_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "blaxel" / "hold-sketch.json"


class BlaxelDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_blaxel_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("blaxel:egress_budget_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("blaxel:fs_quota_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("blaxel:session_ttl_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()