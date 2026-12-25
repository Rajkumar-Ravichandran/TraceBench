"""scrapegraph-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.scrapegraph_discover_import import relai_audit_from_scrapegraph_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "scrapegraph" / "hold-sketch.json"


class ScrapegraphDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_scrapegraph_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("scrapegraph:node_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("scrapegraph:field_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("scrapegraph:hallucination_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()