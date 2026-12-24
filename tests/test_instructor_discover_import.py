"""instructor-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.instructor_discover_import import relai_audit_from_instructor_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "instructor" / "hold-sketch.json"


class InstructorDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_instructor_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("instructor:validation_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("instructor:schema_drift:") for p in patterns))
        self.assertTrue(any(p.startswith("instructor:repair_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()