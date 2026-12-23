"""agentstrace-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.agentstrace_discover_import import relai_audit_from_agentstrace_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "agentstrace" / "hold-sketch.json"


class AgentStraceDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_maps_to_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_agentstrace_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 1)
        self.assertEqual(audit["findings"][0]["pattern"], "agentstrace:validation:missing")


if __name__ == "__main__":
    unittest.main()