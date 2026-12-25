"""mineru-discover-import portable rollup validation."""

import json
import unittest
from pathlib import Path

from tracebench.mineru_discover_import import relai_audit_from_mineru_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "mineru" / "hold-sketch.json"


class MineruDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_yields_extraction_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_mineru_summary(report)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertEqual(audit["gate_status"], "fail")
        self.assertTrue(any(p.startswith("mineru:block_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("mineru:table_span_miss:") for p in patterns))
        self.assertTrue(any(p.startswith("mineru:reading_order_break:") for p in patterns))


if __name__ == "__main__":
    unittest.main()