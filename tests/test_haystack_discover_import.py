"""haystack-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.haystack_discover_import import relai_audit_from_haystack_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "haystack" / "hold-sketch.json"


class HaystackDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_pipeline_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_haystack_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("haystack:retrieval_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("haystack:context_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("haystack:faithfulness_ceiling:") for p in patterns))