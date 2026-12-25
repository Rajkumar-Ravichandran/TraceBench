"""camel-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.camel_discover_import import relai_audit_from_camel_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "camel" / "hold-sketch.json"


class CamelDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_findings(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_camel_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("camel:turn_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("camel:tool_call_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("camel:role_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()