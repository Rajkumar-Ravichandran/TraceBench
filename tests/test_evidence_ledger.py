"""Tests for evidence-ledgers Mini verifier and scorer."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.evidence_ledger import (
    load_jsonl_rows,
    score_evidence_ledger_predictions,
    verify_evidence_ledger_case,
    write_baseline_predictions,
)

ROOT = Path(__file__).resolve().parents[1]
MINI = ROOT / "examples" / "evidence-ledgers"


class EvidenceLedgerTests(unittest.TestCase):
    def test_mini_baseline_perfect_score(self) -> None:
        inputs = load_jsonl_rows(MINI / "inputs.jsonl")
        labels = load_jsonl_rows(MINI / "labels.jsonl")
        predictions_text = write_baseline_predictions(inputs)
        predictions = {
            row["id"]: row
            for row in (
                json.loads(line)
                for line in predictions_text.splitlines()
                if line.strip()
            )
        }
        report = score_evidence_ledger_predictions(inputs, labels, predictions)
        self.assertEqual(report["cases"], 16)
        self.assertEqual(report["gate"]["status"], "pass")
        self.assertEqual(report["verdict_matches"], 16)
        self.assertEqual(report["exact_evidence_matches"], 16)
        self.assertEqual(report["false_successes"], 0)

    def test_verify_contradiction_is_failure(self) -> None:
        case = {
            "id": "x",
            "steps": [
                {"id": "s1", "entity": "btn", "field": "label", "value": "OK"},
                {"id": "s2", "entity": "btn", "field": "label", "value": "Cancel"},
            ],
            "requirements": [
                {"id": "r1", "entity": "btn", "field": "label", "expected": "OK"},
            ],
            "ledger": [{"requirement_id": "r1", "step_id": "s2"}],
        }
        out = verify_evidence_ledger_case(case)
        self.assertEqual(out["verdict"], "failure")
        self.assertEqual(out["evidence_steps"], ["s2"])

    def test_score_rejects_unknown_prediction_id(self) -> None:
        inputs = {"a": {"id": "a", "steps": [], "requirements": [], "ledger": []}}
        labels = {
            "a": {
                "id": "a",
                "expected_verdict": "abstain",
                "evidence_steps": [],
                "outcome": "success",
            },
        }
        with self.assertRaises(Exception):
            score_evidence_ledger_predictions(inputs, labels, {})

    def test_load_jsonl_duplicate_id(self) -> None:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as fh:
            fh.write('{"id": "a", "x": 1}\n{"id": "a", "x": 2}\n')
            path = Path(fh.name)
        try:
            with self.assertRaises(Exception):
                load_jsonl_rows(path)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()