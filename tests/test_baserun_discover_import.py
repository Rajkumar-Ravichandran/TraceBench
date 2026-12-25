"""baserun-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.baserun_discover_import import relai_audit_from_baserun_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "baserun" / "hold-sketch.json"


class BaserunDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_baserun_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("baserun:case_coverage_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("baserun:latency_p95_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("baserun:cost_cap_exceeded:") for p in patterns))


if __name__ == "__main__":
    unittest.main()