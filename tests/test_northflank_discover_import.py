"""northflank-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.northflank_discover_import import relai_audit_from_northflank_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "northflank" / "hold-sketch.json"


class NorthflankDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_northflank_summary(report)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertEqual(audit["gate_status"], "fail")
        self.assertTrue(any(p.startswith("northflank:health_check_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("northflank:revision_lag_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("northflank:autoscale_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()