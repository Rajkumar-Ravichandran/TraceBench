"""crawl4ai-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.crawl4ai_discover_import import relai_audit_from_crawl4ai_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "crawl4ai" / "hold-sketch.json"


class Crawl4aiDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_crawl4ai_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("crawl4ai:crawl_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("crawl4ai:md_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("crawl4ai:js_render_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()