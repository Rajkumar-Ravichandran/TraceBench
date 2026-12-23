"""verifiers-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.verifiers_discover_import import relai_audit_from_verifiers_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "verifiers" / "hold-sketch.json"


class VerifiersDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_verifiers_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("verifiers:rollout_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("verifiers:episode_not_ok:") for p in patterns))