"""Native Agent Learning Kit report audit tests."""

from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from tracebench.agent_learning_report_import import audit_agent_learning_report
from tracebench.cli import main
from tracebench.errors import InputError

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "agent-learning" / "simulation-report.json"
TRANSCRIPT_SENTINEL = "SYNTHETIC_TRANSCRIPT_MUST_NOT_APPEAR_IN_AUDIT"
FAILURE_SENTINEL = "SYNTHETIC_FAILURE_TEXT_MUST_NOT_APPEAR_IN_AUDIT"


def _native_digest(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def _refresh_native_hashes(report: dict[str, Any]) -> None:
    manifest = {key: value for key, value in report["artifacts"].items() if key != "manifest_hash"}
    manifest["entries"] = sorted(manifest["entries"], key=lambda item: item["artifact_id"])
    report["artifacts"]["manifest_hash"] = _native_digest(manifest)
    payload = {key: value for key, value in report.items() if key != "report_hash"}
    payload["test_cases"] = sorted(payload["test_cases"], key=lambda item: item["test_case_id"])
    report["report_hash"] = _native_digest(payload)


def _read_example() -> dict[str, Any]:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


class AgentLearningReportImportTests(unittest.TestCase):
    def test_example_verifies_native_hashes_and_omits_sensitive_content(self) -> None:
        source = _read_example()
        audit = audit_agent_learning_report(source)
        encoded = json.dumps(audit, sort_keys=True)

        self.assertEqual(audit["source_schema"], "futureagi.simulation-report.v1")
        self.assertTrue(audit["integrity_verified"])
        self.assertFalse(audit["execution_complete"])
        self.assertEqual(audit["case_status_counts"], {"completed": 1, "timed_out": 1})
        self.assertEqual(audit["incomplete_case_count"], 1)
        self.assertEqual(audit["quality_assessment"], "not_evaluated_by_tracebench")
        self.assertEqual(audit["release_decision"], "not_produced")
        self.assertNotIn(TRANSCRIPT_SENTINEL, encoded)
        self.assertNotIn(FAILURE_SENTINEL, encoded)
        self.assertNotIn("synthetic-case-timeout", encoded)
        self.assertNotIn("synthetic-agent-learning-run", encoded)
        self.assertNotIn("run_id_digest", encoded)
        self.assertNotIn("Synthetic user", encoded)
        self.assertEqual(
            audit["privacy"],
            {
                "persona_content_included": False,
                "transcript_content_included": False,
                "failure_messages_included": False,
                "case_ids_included": False,
            },
        )

    def test_all_completed_cases_report_execution_complete_without_quality_claim(self) -> None:
        report = _read_example()
        completed_case = copy.deepcopy(report["test_cases"][1])
        completed_case["test_case_id"] = "synthetic-case-second-complete"
        completed_case["status"] = "completed"
        completed_case.pop("failure")
        completed_case["result"] = copy.deepcopy(report["test_cases"][0]["result"])
        completed_case["result"]["transcript"] = "synthetic only"
        report["test_cases"][1] = completed_case
        _refresh_native_hashes(report)

        audit = audit_agent_learning_report(report)

        self.assertTrue(audit["execution_complete"])
        self.assertEqual(audit["incomplete_case_count"], 0)
        self.assertEqual(audit["quality_assessment"], "not_evaluated_by_tracebench")
        self.assertEqual(audit["release_decision"], "not_produced")

    def test_manifest_entry_order_uses_native_manifest_hash_contract(self) -> None:
        report = _read_example()
        report["artifacts"]["entries"] = [
            {
                "artifact_id": "z-artifact",
                "type": "text",
                "path": "synthetic/z.txt",
                "checksum": "sha256:" + "a" * 64,
                "size_bytes": 0,
                "evidence_class": "caller_observed",
                "evidence_source_id": "synthetic-source",
                "redacted": False,
                "metadata": {},
            },
            {
                "artifact_id": "a-artifact",
                "type": "json",
                "uri": "file://synthetic/a.json",
                "checksum": "sha256:" + "b" * 64,
                "size_bytes": 9,
                "evidence_class": "agent_instrumented",
                "evidence_source_id": "synthetic-source",
                "redacted": False,
                "metadata": {},
            },
        ]
        _refresh_native_hashes(report)

        audit = audit_agent_learning_report(report)

        self.assertTrue(audit["integrity_verified"])
        self.assertEqual(audit["case_count"], 2)

    def test_rejects_report_hash_tampering(self) -> None:
        report = _read_example()
        report["test_cases"][0]["result"]["transcript"] += " changed"

        with self.assertRaisesRegex(InputError, "report hash"):
            audit_agent_learning_report(report)

    def test_rejects_manifest_hash_tampering_before_report_hash_check(self) -> None:
        report = _read_example()
        report["artifacts"]["run_id"] = "different-run"

        with self.assertRaisesRegex(InputError, "run_id values must match"):
            audit_agent_learning_report(report)

    def test_rejects_duplicate_case_ids_even_when_hash_is_valid(self) -> None:
        report = _read_example()
        report["test_cases"][1]["test_case_id"] = report["test_cases"][0]["test_case_id"]
        _refresh_native_hashes(report)

        with self.assertRaisesRegex(InputError, "must be unique"):
            audit_agent_learning_report(report)

    def test_rejects_invalid_status_types_and_schema(self) -> None:
        report = _read_example()
        report["status"] = []
        with self.assertRaisesRegex(InputError, "status is not supported"):
            audit_agent_learning_report(report)

        report = _read_example()
        report["schema_version"] = "futureagi.simulation-report.v2"
        with self.assertRaisesRegex(InputError, "schema_version"):
            audit_agent_learning_report(report)

    def test_requires_model_dump_defaults_used_by_native_hash(self) -> None:
        report = _read_example()
        del report["test_cases"][0]["result"]["messages"]
        _refresh_native_hashes(report)

        with self.assertRaisesRegex(InputError, "messages must be an array"):
            audit_agent_learning_report(report)

    def test_keeps_null_values_inside_native_json_fields_when_hashing(self) -> None:
        report = _read_example()
        report["metadata"] = {"nullable": None}
        report["test_cases"][0]["metadata"] = {"nullable": None}
        report["test_cases"][0]["result"]["metadata"] = {"nullable": None}
        report["test_cases"][0]["result"]["messages"] = [{"nullable": None}]
        _refresh_native_hashes(report)

        audit = audit_agent_learning_report(report)

        self.assertTrue(audit["integrity_verified"])

    def test_hashes_typed_persona_fields_without_dropping_json_nulls(self) -> None:
        report = _read_example()
        typed_persona = {
            **report["test_cases"][0]["persona"],
            "identity": {
                "role": "shopper",
                "demographics": {"optional_detail": None},
                "style_notes": [],
            },
            "provenance": {
                "evidence_class": "legacy",
                "calibrated": False,
                "pin": {"optional_detail": None},
                "representativeness_claim": "none",
            },
        }
        report["test_cases"][0]["persona"] = typed_persona
        report["test_cases"][0]["result"]["persona"] = copy.deepcopy(typed_persona)
        _refresh_native_hashes(report)

        audit = audit_agent_learning_report(report)

        self.assertTrue(audit["integrity_verified"])

    def test_cli_writes_a_deterministic_status_only_audit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            first = Path(temporary) / "first.json"
            second = Path(temporary) / "second.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(["agent-learning-report-import", str(EXAMPLE), "--json-out", str(first)]),
                    0,
                )
                self.assertEqual(
                    main(["agent-learning-report-import", str(EXAMPLE), "--json-out", str(second)]),
                    0,
                )

            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertNotIn(TRANSCRIPT_SENTINEL.encode(), first.read_bytes())
            self.assertNotIn(FAILURE_SENTINEL.encode(), first.read_bytes())


if __name__ == "__main__":
    unittest.main()
