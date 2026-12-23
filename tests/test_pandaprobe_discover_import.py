"""pandaprobe-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.pandaprobe_discover_import import relai_audit_from_pandaprobe_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "pandaprobe" / "hold-sketch.json"


class PandaProbeDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_maps_to_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_pandaprobe_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(len(audit["findings"]), 2)
        patterns = {f["pattern"] for f in audit["findings"]}
        self.assertIn("pandaprobe:metric_threshold:tr_91bb-tool-loop", patterns)
        self.assertIn("pandaprobe:span_error:tr_c104-span-error", patterns)


if __name__ == "__main__":
    unittest.main()