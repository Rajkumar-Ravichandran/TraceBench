"""skyvern-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.skyvern_discover_import import relai_audit_from_skyvern_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "skyvern" / "hold-sketch.json"


class SkyvernDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_skyvern_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("skyvern:step_success_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("skyvern:block_rate_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("skyvern:workflow_duration_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()