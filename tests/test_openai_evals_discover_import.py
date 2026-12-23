"""openai-evals-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.openai_evals_discover_import import relai_audit_from_openai_evals_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "openai-evals" / "hold-sketch.json"


class OpenaiEvalsDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_openai_evals_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("openai_evals:pass_rate_floor:") for p in patterns))
        self.assertTrue(any(p.startswith("openai_evals:sample_shortfall:") for p in patterns))