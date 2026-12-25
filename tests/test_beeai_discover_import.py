"""beeai-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.beeai_discover_import import relai_audit_from_beeai_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "beeai" / "hold-sketch.json"


class BeeaiDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_beeai_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("beeai:task_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("beeai:handoff_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("beeai:swarm_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()