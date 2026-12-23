"""ifixai-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.ifixai_discover_import import relai_audit_from_ifixai_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "ifixai" / "hold-sketch.json"


class IFixAiDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate_and_divergence(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_ifixai_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertIn("ifixai:eval_audit_divergence", patterns)
        self.assertTrue(any(p.startswith("ifixai:inspection_fail:B08") for p in patterns))