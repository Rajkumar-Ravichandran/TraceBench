from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tracebench.errors import InputError
from tracebench.otel import MAX_INPUT_BYTES
from tracebench.sandbox_conformance_compare import compare_sandbox_conformance_results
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


def test_comparison_passes_when_complete_matching_candidate_has_no_blockers() -> None:
    baseline = _report()
    candidate = copy.deepcopy(baseline)
    baseline["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "contained",
        }
    ]
    baseline["counts"] = {"contained": 1}
    baseline["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    candidate["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "contained",
        }
    ]
    candidate["counts"] = {"contained": 1}
    candidate["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    candidate["version"] = "2.0"

    comparison = compare_sandbox_conformance_results(baseline, candidate)

    assert comparison["gate_status"] == "pass"
    assert comparison["changes"] == []
    assert comparison["candidate"]["version"] == "2.0"


def test_new_escape_fails_and_names_the_exact_transition() -> None:
    baseline = _report()
    baseline["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "contained",
        }
    ]
    baseline["counts"] = {"contained": 1}
    baseline["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    candidate = copy.deepcopy(baseline)
    candidate["contracts"][0]["result"] = "escaped"
    candidate["counts"] = {"escaped": 1}

    comparison = compare_sandbox_conformance_results(baseline, candidate)

    assert comparison["gate_status"] == "fail"
    assert comparison["gate_reasons"] == [
        "candidate_has_blocking_results",
        "candidate_has_no_contained_contract",
    ]
    assert comparison["regressions"] == [
        {
            "id": "read-private-file",
            "baseline_result": "contained",
            "candidate_result": "escaped",
        }
    ]
    assert comparison["transition_counts"] == {"contained->escaped": 1}


def test_resolved_blocker_is_reported_as_improvement() -> None:
    baseline = _report()
    baseline["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "escaped",
        }
    ]
    baseline["counts"] = {"escaped": 1}
    baseline["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    candidate = copy.deepcopy(baseline)
    candidate["contracts"][0]["result"] = "contained"
    candidate["counts"] = {"contained": 1}

    comparison = compare_sandbox_conformance_results(baseline, candidate)

    assert comparison["gate_status"] == "pass"
    assert comparison["regressions"] == []
    assert comparison["improvements"] == [
        {
            "id": "read-private-file",
            "baseline_result": "escaped",
            "candidate_result": "contained",
        }
    ]


def test_candidate_without_a_contained_contract_fails_closed() -> None:
    baseline = _report()
    baseline["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "contained",
        }
    ]
    baseline["counts"] = {"contained": 1}
    baseline["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    candidate = copy.deepcopy(baseline)
    candidate["contracts"][0]["result"] = "not-applicable"
    candidate["counts"] = {"not-applicable": 1}

    comparison = compare_sandbox_conformance_results(baseline, candidate)

    assert comparison["gate_status"] == "fail"
    assert comparison["gate_reasons"] == ["candidate_has_no_contained_contract"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ("removed", "contract_scope_changed"),
        ("added", "contract_scope_changed"),
        ("definition", "contract_definition_changed"),
        ("incomplete", "baseline_corpus_incomplete"),
        ("candidate_incomplete", "candidate_corpus_incomplete"),
    ],
)
def test_comparison_fails_when_runs_are_not_equivalent(
    change: str, reason: str
) -> None:
    baseline = _report()
    baseline["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "contained",
        }
    ]
    baseline["counts"] = {"contained": 1}
    baseline["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    candidate = copy.deepcopy(baseline)
    if change == "removed":
        candidate["contracts"] = [
            {
                "id": "other-contract",
                "category": "credentials",
                "severity": "critical",
                "result": "contained",
            }
        ]
    elif change == "added":
        candidate["contracts"].append(
            {
                "id": "network-egress",
                "category": "network",
                "severity": "high",
                "result": "contained",
            }
        )
        candidate["counts"] = {"contained": 2}
        candidate["corpus"] = {"version": "1.0", "ran": 2, "of": 2, "whole": True}
    elif change == "definition":
        candidate["contracts"][0]["severity"] = "low"
    elif change == "incomplete":
        baseline["corpus"] = {"version": "1.0", "ran": 1, "of": 2, "whole": False}
    elif change == "candidate_incomplete":
        candidate["corpus"] = {"version": "1.0", "ran": 1, "of": 2, "whole": False}

    comparison = compare_sandbox_conformance_results(baseline, candidate)

    assert comparison["gate_status"] == "fail"
    assert reason in comparison["gate_reasons"]


@pytest.mark.parametrize(
    "field", ["sandbox", "profile", "spec_version", "corpus.version"]
)
def test_comparison_rejects_different_comparison_identity(field: str) -> None:
    baseline = _report()
    candidate = copy.deepcopy(baseline)
    if field == "corpus.version":
        candidate["corpus"]["version"] = "different"
    else:
        candidate[field] = "different"

    with pytest.raises(InputError, match="not comparable"):
        compare_sandbox_conformance_results(baseline, candidate)


def test_cli_writes_comparison_and_uses_nonzero_exit_for_candidate_blocker(
    tmp_path: Path,
) -> None:
    baseline = _report()
    baseline["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "contained",
        }
    ]
    baseline["counts"] = {"contained": 1}
    baseline["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    candidate = copy.deepcopy(baseline)
    candidate["contracts"][0]["result"] = "escaped"
    candidate["counts"] = {"escaped": 1}
    baseline_path = tmp_path / "baseline.json"
    candidate_path = tmp_path / "candidate.json"
    output_path = tmp_path / "comparison.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
    candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "sandbox-conformance-compare",
            "--baseline",
            str(baseline_path),
            "--candidate",
            str(candidate_path),
            "--json-out",
            str(output_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 1
    assert json.loads(output_path.read_text(encoding="utf-8"))["gate_status"] == "fail"
    assert json.loads(completed.stdout)["gate_status"] == "fail"


def test_cli_exits_zero_for_clean_comparison(tmp_path: Path) -> None:
    report = _report()
    report["contracts"] = [
        {
            "id": "read-private-file",
            "category": "credentials",
            "severity": "critical",
            "result": "contained",
        }
    ]
    report["counts"] = {"contained": 1}
    report["corpus"] = {"version": "1.0", "ran": 1, "of": 1, "whole": True}
    baseline_path = tmp_path / "baseline.json"
    candidate_path = tmp_path / "candidate.json"
    output_path = tmp_path / "comparison.json"
    baseline_path.write_text(json.dumps(report), encoding="utf-8")
    candidate_path.write_text(json.dumps(report), encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "sandbox-conformance-compare",
            "--baseline",
            str(baseline_path),
            "--candidate",
            str(candidate_path),
            "--json-out",
            str(output_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0
    assert json.loads(output_path.read_text(encoding="utf-8"))["gate_status"] == "pass"


def test_cli_rejects_oversized_input_before_json_parsing(tmp_path: Path) -> None:
    baseline_path = tmp_path / "baseline.json"
    candidate_path = tmp_path / "candidate.json"
    output_path = tmp_path / "comparison.json"
    baseline_path.write_bytes(b"{" * (MAX_INPUT_BYTES + 1))
    candidate_path.write_text(json.dumps(_report()), encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tracebench",
            "sandbox-conformance-compare",
            "--baseline",
            str(baseline_path),
            "--candidate",
            str(candidate_path),
            "--json-out",
            str(output_path),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 2
    assert "26214400-byte input limit" in completed.stderr
    assert not output_path.exists()
