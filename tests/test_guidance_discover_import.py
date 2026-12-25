"""guidance-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.guidance_discover_import import relai_audit_from_guidance_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "guidance" / "hold-sketch.json"


class GuidanceDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_yields_template_step_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_guidance_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("guidance:branch_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("guidance:budget_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("guidance:divergence_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()