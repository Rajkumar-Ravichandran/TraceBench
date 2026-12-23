"""mlebench-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.mlebench_discover_import import relai_audit_from_mlebench_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "mlebench" / "hold-sketch.json"


class MLEBenchDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate_and_floor_finding(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_mlebench_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertIn("mlebench:any_medal_pct_below_floor", patterns)
        self.assertTrue(any(p.startswith("mlebench:no_submission:") for p in patterns))