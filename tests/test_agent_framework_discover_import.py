"""agent-framework-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.agent_framework_discover_import import relai_audit_from_agent_framework_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "agent-framework" / "hold-sketch.json"


class AgentFrameworkDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_expected_gap_patterns(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_agent_framework_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("agent_framework:plugin_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("agent_framework:hook_miss_spike:") for p in patterns))
        self.assertTrue(any(p.startswith("agent_framework:session_ceiling:") for p in patterns))


if __name__ == "__main__":
    unittest.main()