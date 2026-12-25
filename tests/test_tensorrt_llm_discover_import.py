"""tensorrt-llm-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.tensorrt_llm_discover_import import relai_audit_from_tensorrt_llm_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "tensorrt-llm" / "hold-sketch.json"


class TensorrtLlmDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_engine_build_gaps(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_tensorrt_llm_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = [f["pattern"] for f in audit["findings"]]
        self.assertTrue(any(p.startswith("tensorrt_llm:fusion_shortfall:") for p in patterns))
        self.assertTrue(any(p.startswith("tensorrt_llm:workspace_overrun:") for p in patterns))
        self.assertTrue(any(p.startswith("tensorrt_llm:build_latency_ceiling:") for p in patterns))