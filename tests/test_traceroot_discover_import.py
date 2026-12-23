"""traceroot-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.traceroot_discover_import import relai_audit_from_traceroot_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "traceroot" / "hold-sketch.json"


class TracerootDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_maps_to_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_traceroot_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertIn("traceroot:scorer_threshold:wx_rain_denver", patterns)
        self.assertIn("traceroot:case_error:wx_api_timeout", patterns)


if __name__ == "__main__":
    unittest.main()