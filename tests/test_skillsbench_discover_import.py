"""skillsbench-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.skillsbench_discover_import import relai_audit_from_skillsbench_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "skillsbench" / "hold-sketch.json"


class TestSkillsbenchDiscoverImport(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_skillsbench_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)