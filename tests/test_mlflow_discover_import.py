"""mlflow-discover-import portable rollup validation."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tracebench.errors import InputError
from tracebench.mlflow_discover_import import relai_audit_from_mlflow_summary

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "mlflow" / "hold-sketch.json"


class MlflowDiscoverImportTests(unittest.TestCase):
    def test_hold_sketch_produces_fail_gate(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        audit = relai_audit_from_mlflow_summary(report)
        self.assertEqual(audit["gate_status"], "fail")
        patterns = {row["pattern"] for row in audit["findings"]}
        self.assertTrue(any(p.startswith("mlflow:pass_rate_floor:") for p in patterns))
        self.assertTrue(any(p.startswith("mlflow:sample_shortfall:") for p in patterns))

    def test_scorer_names_are_deduplicated_after_whitespace_normalization(self) -> None:
        report = json.loads(SKETCH.read_text(encoding="utf-8"))
        report["summary"].update({
            "scorer_count": 2,
            "scorers_passed": 2,
            "coverage_shortfall_count": 0,
            "gate_verdict": "pass",
        })
        report["scorer_results"] = [
            {
                "scorer_name": "judge",
                "assessments_required": 1,
                "assessments_observed": 1,
                "pass_count": 1,
                "pass_rate_milli": 1000,
                "passed": True,
            },
            {
                "scorer_name": " judge ",
                "assessments_required": 1,
                "assessments_observed": 1,
                "pass_count": 1,
                "pass_rate_milli": 1000,
                "passed": True,
            },
        ]

        with self.assertRaisesRegex(InputError, "duplicate scorer_name 'judge'"):
            relai_audit_from_mlflow_summary(report)
