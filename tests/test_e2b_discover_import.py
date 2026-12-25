"""e2b-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.e2b_discover_import import relai_audit_from_e2b_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "e2b" / "hold-sketch.json"


class E2bDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_e2b_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("e2b:resource_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("e2b:timeout_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("e2b:sandbox_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()