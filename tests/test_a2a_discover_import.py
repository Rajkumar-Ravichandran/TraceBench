"""a2a-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.a2a_discover_import import relai_audit_from_a2a_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "a2a" / "hold-sketch.json"


class A2aDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_findings(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_a2a_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("a2a:delivery_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("a2a:payload_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("a2a:session_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()