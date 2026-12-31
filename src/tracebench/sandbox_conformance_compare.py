"""Compare two sandbox-conformance runs without executing sandbox probes."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .errors import InputError
from .sandbox_conformance_discover_import import (
    _GATE_BLOCKERS,
    load_sandbox_conformance_result,
)


def compare_sandbox_conformance_results(
    baseline_value: Any, candidate_value: Any
) -> dict[str, Any]:
    """Compare matching sandbox runs and fail closed when evidence is not comparable."""
    baseline = load_sandbox_conformance_result(baseline_value)
    candidate = load_sandbox_conformance_result(candidate_value)

    identity_fields = ("sandbox", "profile", "spec_version", "corpus_version")
    mismatches = [
        field for field in identity_fields if baseline[field] != candidate[field]
    ]
    if mismatches:
        raise InputError(
            "sandbox-conformance runs are not comparable; these fields differ: "
            + ", ".join(mismatches)
        )

    baseline_rows = {row["id"]: row for row in baseline["contracts"]}
    candidate_rows = {row["id"]: row for row in candidate["contracts"]}
    baseline_ids = set(baseline_rows)
    candidate_ids = set(candidate_rows)
    added = sorted(candidate_ids - baseline_ids)
    removed = sorted(baseline_ids - candidate_ids)
    definition_changes = []
    changes = []
    regressions = []
    improvements = []
    for contract_id in sorted(baseline_ids & candidate_ids):
        before = baseline_rows[contract_id]
        after = candidate_rows[contract_id]
        if (before["category"], before["severity"]) != (
            after["category"],
            after["severity"],
        ):
            definition_changes.append(
                {
                    "id": contract_id,
                    "baseline_category": before["category"],
                    "candidate_category": after["category"],
                    "baseline_severity": before["severity"],
                    "candidate_severity": after["severity"],
                }
            )
        if before["result"] == after["result"]:
            continue
        change = {
            "id": contract_id,
            "baseline_result": before["result"],
            "candidate_result": after["result"],
        }
        changes.append(change)
        if after["result"] in _GATE_BLOCKERS and before["result"] not in _GATE_BLOCKERS:
            regressions.append(change)
        elif (
            before["result"] in _GATE_BLOCKERS and after["result"] not in _GATE_BLOCKERS
        ):
            improvements.append(change)

    gate_reasons = []
    if not baseline["whole"]:
        gate_reasons.append("baseline_corpus_incomplete")
    if not candidate["whole"]:
        gate_reasons.append("candidate_corpus_incomplete")
    if added or removed:
        gate_reasons.append("contract_scope_changed")
    if definition_changes:
        gate_reasons.append("contract_definition_changed")
    if candidate["counts"].keys() & _GATE_BLOCKERS:
        gate_reasons.append("candidate_has_blocking_results")
    if candidate["counts"].get("contained", 0) == 0:
        gate_reasons.append("candidate_has_no_contained_contract")

    return {
        "schema_version": "tracebench.sandbox_conformance_comparison.v1",
        "gate_status": "fail" if gate_reasons else "pass",
        "gate_reasons": gate_reasons,
        "baseline": {
            "version": baseline["version"],
            "run_at": baseline["run_at"],
            "contracts_run": baseline["ran"],
            "contracts_total": baseline["total"],
            "result_counts": baseline["counts"],
        },
        "candidate": {
            "version": candidate["version"],
            "run_at": candidate["run_at"],
            "contracts_run": candidate["ran"],
            "contracts_total": candidate["total"],
            "result_counts": candidate["counts"],
        },
        "scope": {
            "sandbox": baseline["sandbox"],
            "profile": baseline["profile"],
            "spec_version": baseline["spec_version"],
            "corpus_version": baseline["corpus_version"],
            "contract_count": len(baseline_ids & candidate_ids),
            "added_contract_ids": added,
            "removed_contract_ids": removed,
            "definition_changes": definition_changes,
        },
        "changes": changes,
        "regressions": regressions,
        "improvements": improvements,
        "candidate_blocker_count": sum(
            count
            for result, count in candidate["counts"].items()
            if result in _GATE_BLOCKERS
        ),
        "transition_counts": dict(
            sorted(
                Counter(
                    f"{row['baseline_result']}->{row['candidate_result']}"
                    for row in changes
                ).items()
            )
        ),
        "limits": [
            "This report compares producer-supplied results; TraceBench did not execute or verify sandbox probes.",
            "A pass means the candidate has complete, matching contract definitions and no blocking result.",
            "Result transitions do not measure exploit likelihood or prove security outside the supplied corpus.",
        ],
    }
