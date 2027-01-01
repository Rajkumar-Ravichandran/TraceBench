from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.cloudflare_security_audit_import import (
    MAX_REPORT_BYTES,
    load_cloudflare_security_findings,
    relai_audit_from_cloudflare_security_findings,
)
from tracebench.errors import InputError

SKETCH = (
    Path(__file__).parents[1]
    / "examples"
    / "cloudflare-security-audit"
    / "findings-sketch.json"
)


class CloudflareSecurityAuditImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = json.loads(SKETCH.read_text(encoding="utf-8"))

    def test_maps_verdicts_without_copying_finding_text_or_payloads(self) -> None:
        audit = relai_audit_from_cloudflare_security_findings(self.raw)
        self.assertEqual(audit["gate_status"], "fail")
        self.assertEqual(
            audit["summary"],
            {
                "confirmed": 1,
                "needs_validation": 1,
                "rejected": 1,
            },
        )
        self.assertEqual(len(audit["findings"]), 3)
        self.assertEqual(
            audit["findings"][0]["pattern"], "cloudflare-security-audit:confirmed"
        )
        self.assertEqual(
            audit["findings"][1]["pattern"],
            "cloudflare-security-audit:needs_validation",
        )
        self.assertEqual(audit["findings"][2]["kind"], "contrast")
        self.assertEqual(
            audit["findings"][2]["pattern"], "cloudflare-security-audit:rejected"
        )
        serialized = json.dumps(audit)
        self.assertNotIn("local files to a remote endpoint", serialized)
        self.assertNotIn("Synthetic evidence location", serialized)
        self.assertNotIn("synthetic input", serialized)
        self.assertIn("scripts/demo.js:14", serialized)
        self.assertIn("skills/demo/SKILL.md:8", serialized)

    def test_findings_without_coverage_cannot_produce_a_passing_gate(self) -> None:
        candidate_only = [
            row for row in self.raw if row["verdict"] == "needs_validation"
        ]
        rejected_only = [row for row in self.raw if row["verdict"] == "rejected"]
        self.assertEqual(
            relai_audit_from_cloudflare_security_findings(candidate_only)[
                "gate_status"
            ],
            "unknown",
        )
        self.assertEqual(
            relai_audit_from_cloudflare_security_findings(rejected_only)["gate_status"],
            "unknown",
        )
        self.assertEqual(
            relai_audit_from_cloudflare_security_findings(rejected_only)[
                "coverage_assessment"
            ]["status"],
            "not_assessed",
        )
        rejected_audit = relai_audit_from_cloudflare_security_findings(rejected_only)
        self.assertEqual(len(rejected_audit["findings"]), 1)
        self.assertEqual(rejected_audit["findings"][0]["kind"], "contrast")
        self.assertEqual(rejected_audit["priority_shortlist"], [])
        self.assertEqual(
            relai_audit_from_cloudflare_security_findings([])["gate_status"], "unknown"
        )

    def test_output_is_deterministic_for_reordered_input(self) -> None:
        first = relai_audit_from_cloudflare_security_findings(self.raw)
        second = relai_audit_from_cloudflare_security_findings(list(reversed(self.raw)))
        self.assertEqual(first, second)

    def test_benchmark_id_changes_when_verdict_changes(self) -> None:
        original = relai_audit_from_cloudflare_security_findings(self.raw)
        changed = json.loads(json.dumps(self.raw))
        changed[0]["verdict"] = "needs_validation"
        changed[0].pop("root_cause")
        changed[0].pop("intended_behavior")
        changed[0].pop("severity")
        changed[0].pop("confidence")
        changed[0]["claimed_root_cause"] = "Synthetic unresolved candidate."
        changed[0]["blockers"] = ["Additional validation is needed."]
        self.assertNotEqual(
            original["benchmark_id"],
            relai_audit_from_cloudflare_security_findings(changed)["benchmark_id"],
        )

    def test_benchmark_id_changes_when_trace_location_changes(self) -> None:
        original = relai_audit_from_cloudflare_security_findings(self.raw)
        changed = json.loads(json.dumps(self.raw))
        changed[0]["trace"][0]["line"] += 1
        self.assertNotEqual(
            original["benchmark_id"],
            relai_audit_from_cloudflare_security_findings(changed)["benchmark_id"],
        )

    def test_duplicate_fingerprints_are_rejected(self) -> None:
        duplicate = [
            self.raw[0],
            {**self.raw[1], "fingerprint": self.raw[0]["fingerprint"]},
        ]
        with self.assertRaisesRegex(InputError, "duplicate finding fingerprint"):
            load_cloudflare_security_findings(duplicate)

    def test_rejects_invalid_verdict_path_and_line(self) -> None:
        invalid_verdict = [{**self.raw[0], "verdict": []}]
        with self.assertRaisesRegex(InputError, "verdict must be"):
            load_cloudflare_security_findings(invalid_verdict)

        invalid_path = json.loads(json.dumps(self.raw[0]))
        invalid_path["evidence"][0]["file"] = "../private/secret.txt"
        with self.assertRaisesRegex(InputError, "safe repository-relative path"):
            load_cloudflare_security_findings([invalid_path])

        invalid_line = json.loads(json.dumps(self.raw[0]))
        invalid_line["evidence"][0]["line"] = True
        with self.assertRaisesRegex(InputError, "positive integer"):
            load_cloudflare_security_findings([invalid_line])

    def test_rejects_unsupported_severity_and_empty_candidate_blockers(self) -> None:
        invalid_severity = json.loads(json.dumps(self.raw[0]))
        invalid_severity["severity"]["overall_severity"] = "urgent"
        with self.assertRaisesRegex(InputError, "severity.overall_severity"):
            load_cloudflare_security_findings([invalid_severity])

        invalid_candidate = json.loads(json.dumps(self.raw[1]))
        invalid_candidate["blockers"] = []
        with self.assertRaisesRegex(InputError, "blockers"):
            load_cloudflare_security_findings([invalid_candidate])

    def test_cli_writes_deterministic_local_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first_path = Path(tmp) / "first.json"
            second_path = Path(tmp) / "second.json"
            for out in (first_path, second_path):
                self.assertEqual(
                    main(
                        [
                            "cloudflare-security-audit-import",
                            str(SKETCH),
                            "--json-out",
                            str(out),
                        ]
                    ),
                    0,
                )
            first = first_path.read_bytes()
            self.assertEqual(first, second_path.read_bytes())
            self.assertEqual(json.loads(first)["gate_status"], "fail")

    def test_cli_rejects_output_over_input(self) -> None:
        self.assertEqual(
            main(
                [
                    "cloudflare-security-audit-import",
                    str(SKETCH),
                    "--json-out",
                    str(SKETCH),
                ]
            ),
            2,
        )

    def test_cli_rejects_nonstandard_json_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "findings.json"
            output = Path(tmp) / "audit.json"
            source.write_text('[{"unused": NaN}]', encoding="utf-8")
            self.assertEqual(
                main(
                    [
                        "cloudflare-security-audit-import",
                        str(source),
                        "--json-out",
                        str(output),
                    ]
                ),
                2,
            )
            self.assertFalse(output.exists())

    def test_cli_rejects_duplicate_keys_and_oversized_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "findings.json"
            output = Path(tmp) / "audit.json"
            source.write_text(
                '[{"verdict":"confirmed","verdict":"rejected"}]', encoding="utf-8"
            )
            self.assertEqual(
                main(
                    [
                        "cloudflare-security-audit-import",
                        str(source),
                        "--json-out",
                        str(output),
                    ]
                ),
                2,
            )
            self.assertFalse(output.exists())

            source.write_bytes(b"[]" + b" " * MAX_REPORT_BYTES)
            self.assertEqual(
                main(
                    [
                        "cloudflare-security-audit-import",
                        str(source),
                        "--json-out",
                        str(output),
                    ]
                ),
                2,
            )
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
