"""firecrawl-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.firecrawl_discover_import import relai_audit_from_firecrawl_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "firecrawl" / "hold-sketch.json"


class FirecrawlDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_yields_three_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_firecrawl_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("firecrawl:fetch_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("firecrawl:block_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("firecrawl:depth_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()