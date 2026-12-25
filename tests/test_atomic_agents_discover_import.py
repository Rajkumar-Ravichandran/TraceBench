"""atomic-agents-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.atomic_agents_discover_import import relai_audit_from_atomic_agents_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "atomic-agents" / "hold-sketch.json"


class AtomicAgentsDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_atomic_agents_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("atomic_agents:slot_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("atomic_agents:token_overrun_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("atomic_agents:capability_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()