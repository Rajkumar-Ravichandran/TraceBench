"""daytona-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.daytona_discover_import import relai_audit_from_daytona_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "daytona" / "hold-sketch.json"


class DaytonaDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_daytona_summary(report)
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertEqual(audit["gate_status"], "fail")
        self.assertTrue(any(p.startswith("daytona:port_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("daytona:sync_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("daytona:workspace_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()