"""baml-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.baml_discover_import import relai_audit_from_baml_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "baml" / "hold-sketch.json"


class BamlDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_baml_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("baml:schema_gap:") for p in patterns))
        self.assertTrue(any(p.startswith("baml:retry_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("baml:parse_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()