"""clawbench-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.clawbench_discover_import import relai_audit_from_clawbench_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "clawbench" / "hold-sketch.json"


class ClawBenchDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_maps_to_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_clawbench_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertIn("clawbench:request_check_fail:v2-088-food-delivery-tip", patterns)
        self.assertIn("clawbench:judge_fail:v2-101-jobs-apply-upload", patterns)


if __name__ == "__main__":
    unittest.main()