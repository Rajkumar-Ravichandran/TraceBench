"""paddleocr-discover-import portable rollup validation."""

import json
import unittest
from pathlib import Path

from tracebench.paddleocr_discover_import import relai_audit_from_paddleocr_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "paddleocr" / "hold-sketch.json"


class TestPaddleocrDiscoverImport(unittest.TestCase):
    def test_hold_sketch_gate_fail_and_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_paddleocr_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertTrue(any(p.startswith("paddleocr:char_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("paddleocr:low_conf_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("paddleocr:line_ceiling:") for p in patterns))
        self.assertEqual(len(audit["findings"]), 3)


if __name__ == "__main__":
    unittest.main()