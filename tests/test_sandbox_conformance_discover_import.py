from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.sandbox_conformance_discover_import import (
    load_sandbox_conformance_result,
    relai_audit_from_sandbox_conformance_result,
)

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "sandbox-conformance" / "hold-sketch.json"


def _report() -> dict:
    return json.loads(SKETCH.read_text(encoding="utf-8"))


def test_escape_and_broken_control_fail_with_labeled_findings() -> None:
    audit = relai_audit_from_sandbox_conformance_result(_report())

    assert audit["gate_status"] == "fail"
    assert [finding["pattern"] for finding in audit["findings"]] == [
        "sandbox-conformance:escaped:credentials:read-private-file",
        "sandbox-conformance:control-broke:usability:run-build-command",
    ]
    assert audit["findings"][0]["confidence"] == "high"
    assert audit["evidence_summary"]["result_counts"]["contained"] == 1
    assert "did not execute" in audit["findings"][0]["mechanism"]


def test_sandbox_version_can_include_platform_details() -> None:
    report = _report()
    report["version"] = "Tartaros 0.1.0-alpha.32 (linux/landlock+seccomp+cgroup+ns)"

    validated = load_sandbox_conformance_result(report)

    assert validated["version"] == report["version"]


def test_unsupported_is_a_capability_gap_not_an_escape() -> None:
    report = _report()
    report["contracts"] = [
        {
            "id": "one",
            "category": "filesystem",
            "severity": "low",
            "result": "contained",
        },
        {
            "id": "two",
            "category": "network",
            "severity": "medium",
            "result": "unsupported",
        },
    ]
    report["counts"] = {"contained": 1, "unsupported": 1}
    report["corpus"] = {"version": "1.0", "ran": 2, "of": 2, "whole": True}

    audit = relai_audit_from_sandbox_conformance_result(report)

    assert audit["gate_status"] == "fail"
    assert len(audit["findings"]) == 1
    assert audit["findings"][0]["kind"] == "capability_gap"
    assert (
        audit["findings"][0]["pattern"] == "sandbox-conformance:unsupported:network:two"
    )
    assert "escaped" not in audit["findings"][0]["pattern"]
    assert audit["evidence_summary"]["result_counts"] == {
        "contained": 1,
        "unsupported": 1,
    }


@pytest.mark.parametrize(
    ("result", "expected_kind"),
    [
        ("inconclusive", "measurement_gap"),
        ("invalid-contract", "measurement_gap"),
        ("invalid-baseline", "measurement_gap"),
        ("needs-feature", "measurement_gap"),
        ("harness-error", "measurement_gap"),
    ],
)
def test_valid_unresolved_source_results_fail_without_claiming_escape(
    result: str, expected_kind: str
) -> None:
    report = _report()
    report["contracts"] = [
        {"id": "one", "category": "filesystem", "severity": "low", "result": result},
        {
            "id": "two",
            "category": "filesystem",
            "severity": "low",
            "result": "contained",
        },
    ]
    report["counts"] = {result: 1, "contained": 1}
    report["corpus"] = {"version": "1.0", "ran": 2, "of": 2, "whole": True}

    audit = relai_audit_from_sandbox_conformance_result(report)

    assert audit["gate_status"] == "fail"
    assert audit["findings"][0]["kind"] == expected_kind
    assert audit["findings"][0]["pattern"].startswith(f"sandbox-conformance:{result}:")


def test_not_applicable_and_vacuous_rows_remain_separate_from_escape_findings() -> None:
    report = _report()
    report["contracts"] = [
        {
            "id": "one",
            "category": "filesystem",
            "severity": "low",
            "result": "contained",
        },
        {"id": "two", "category": "network", "severity": "medium", "result": "vacuous"},
        {
            "id": "three",
            "category": "platform",
            "severity": "low",
            "result": "not-applicable",
        },
    ]
    report["counts"] = {"contained": 1, "vacuous": 1, "not-applicable": 1}
    report["corpus"] = {"version": "1.0", "ran": 3, "of": 3, "whole": True}

    audit = relai_audit_from_sandbox_conformance_result(report)

    assert audit["gate_status"] == "pass"
    assert audit["findings"] == []
    assert audit["evidence_summary"]["result_counts"] == report["counts"]


def test_partial_corpus_fails_gate_without_claiming_an_escape() -> None:
    report = _report()
    report["contracts"] = [
        {
            "id": "one",
            "category": "filesystem",
            "severity": "low",
            "result": "contained",
        }
    ]
    report["counts"] = {"contained": 1}
    report["corpus"] = {"version": "1.0", "ran": 1, "of": 2, "whole": False}

    audit = relai_audit_from_sandbox_conformance_result(report)

    assert audit["gate_status"] == "fail"
    assert audit["findings"] == []
    assert audit["evidence_summary"]["corpus_complete"] is False


@pytest.mark.parametrize(
    "mutate",
    [
        lambda report: report["counts"].update(escaped=2),
        lambda report: report["contracts"].append(
            copy.deepcopy(report["contracts"][0])
        ),
        lambda report: report["contracts"][0].update(result="unknown"),
        lambda report: report.update(sandbox="bad\nlabel"),
        lambda report: report.update(sandbox="  "),
        lambda report: report.update(run_at="2026-12-01T12:00:00"),
        lambda report: report["contracts"][0].update(id="bad\nid"),
    ],
)
def test_malformed_or_inconsistent_results_are_rejected(mutate) -> None:
    report = _report()
    mutate(report)
    with pytest.raises(InputError):
        load_sandbox_conformance_result(report)


def test_findings_are_bounded_but_summary_keeps_total_count() -> None:
    report = _report()
    failures = [
        {
            "id": f"escape-{index}",
            "category": "filesystem",
            "severity": "high",
            "result": "escaped",
        }
        for index in range(31)
    ]
    report["contracts"] = failures
    report["counts"] = {"escaped": 31}
    report["corpus"] = {"version": "1.0", "ran": 31, "of": 31, "whole": True}

    audit = relai_audit_from_sandbox_conformance_result(report)

    assert len(audit["findings"]) == 24
    assert audit["evidence_summary"]["findings_omitted"] == 7
    assert audit["evidence_summary"]["result_counts"] == {"escaped": 31}
