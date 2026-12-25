"""deepseek-ocr-discover-import portable rollup validation."""

import json
import unittest
from pathlib import Path

from tracebench.deepseek_ocr_discover_import import relai_audit_from_deepseek_ocr_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "deepseek-ocr" / "hold-sketch.json"


class TestDeepseekOcrDiscoverImport(unittest.TestCase):
    def test_hold_sketch_gate_fail_and_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_deepseek_ocr_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertTrue(any(p.startswith("deepseek_ocr:coverage_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("deepseek_ocr:span_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("deepseek_ocr:tile_ceiling:") for p in patterns))
        self.assertEqual(len(audit["findings"]), 3)


if __name__ == "__main__":
    unittest.main()