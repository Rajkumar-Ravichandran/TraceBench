"""Evidence Ledgers Mini verifier and scorer (stevezkw1998/evidence-ledgers, MIT code).

Reference logic for auditing compressed GUI trajectories: abstain when evidence
is missing, fail on contradiction, succeed only with decision-minimal pointers.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .errors import InputError

VERDICTS = ("success", "failure", "abstain")


def load_jsonl_rows(path: Path) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise InputError(f"{path}:{line_no}: invalid JSON: {exc.msg}") from exc
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
            raise InputError(f"{path}:{line_no}: expected a record with a nonempty string id")
        if row["id"] in rows:
            raise InputError(f"{path}:{line_no}: duplicate id {row['id']!r}")
        rows[row["id"]] = row
    return rows


def verify_evidence_ledger_case(case: dict[str, Any]) -> dict[str, Any]:
    steps = case["steps"]
    by_id = {step["id"]: step for step in steps}
    latest = {(step["entity"], step["field"]): step["id"] for step in steps}

    pointers: dict[str, list[str]] = defaultdict(list)
    for claim in case["ledger"]:
        pointers[claim["requirement_id"]].append(claim["step_id"])

    supported: set[str] = set()
    contradicted: set[str] = set()
    num_matches = 0
    for requirement in case["requirements"]:
        offered = pointers[requirement["id"]]
        if len(offered) != 1:
            continue
        step = by_id.get(offered[0])
        key = (requirement["entity"], requirement["field"])
        if step is None or (step["entity"], step["field"]) != key or step["id"] != latest[key]:
            continue
        if step["value"] == requirement["expected"]:
            supported.add(step["id"])
            num_matches += 1
        else:
            contradicted.add(step["id"])

    if contradicted:
        verdict, evidence = "failure", contradicted
    elif case["requirements"] and num_matches == len(case["requirements"]):
        verdict, evidence = "success", supported
    else:
        verdict, evidence = "abstain", set()

    return {"id": case["id"], "verdict": verdict, "evidence_steps": sorted(evidence)}


def _matching_ids(expected: dict[str, Any], actual: dict[str, Any], name: str) -> None:
    missing = sorted(set(expected) - set(actual))
    unknown = sorted(set(actual) - set(expected))
    if missing or unknown:
        raise InputError(f"{name} id mismatch: missing={missing!r}; unknown={unknown!r}")


def _evidence_set(
    value: Any,
    allowed: set[str],
    row_id: str,
    name: str,
) -> set[str]:
    if not isinstance(value, list) or any(not isinstance(step, str) for step in value):
        raise InputError(f"{name} {row_id!r}: evidence_steps must be a list of strings")
    result = set(value)
    if len(result) != len(value):
        raise InputError(f"{name} {row_id!r}: duplicate evidence step ids")
    unknown = sorted(result - allowed)
    if unknown:
        raise InputError(f"{name} {row_id!r}: unknown evidence step ids: {unknown!r}")
    return result


def score_evidence_ledger_predictions(
    inputs: dict[str, dict[str, Any]],
    labels: dict[str, dict[str, Any]],
    predictions: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if not inputs:
        raise InputError("cannot score an empty suite")
    _matching_ids(inputs, labels, "label")
    _matching_ids(inputs, predictions, "prediction")
    count: Counter[str] = Counter()
    verdict_matches = evidence_matches = false_successes = outcome_failures = 0
    for row_id, case in inputs.items():
        pred, label = predictions[row_id], labels[row_id]
        verdict = pred.get("verdict")
        expected = label.get("expected_verdict")
        outcome = label.get("outcome")
        if verdict not in VERDICTS:
            raise InputError(f"prediction {row_id!r}: invalid verdict {verdict!r}")
        if expected not in VERDICTS or outcome not in ("success", "failure"):
            raise InputError(f"label {row_id!r}: invalid expected verdict or outcome")
        valid_steps = {step["id"] for step in case["steps"]}
        predicted_steps = _evidence_set(pred.get("evidence_steps"), valid_steps, row_id, "prediction")
        expected_steps = _evidence_set(label.get("evidence_steps"), valid_steps, row_id, "label")

        count[verdict] += 1
        verdict_matches += verdict == expected
        evidence_matches += predicted_steps == expected_steps
        outcome_failures += outcome == "failure"
        false_successes += outcome == "failure" and verdict == "success"

    total = len(inputs)
    resolved = count["success"] + count["failure"]
    return {
        "schema_version": 1,
        "producer": "tracebench.evidence-ledger-score",
        "cases": total,
        "verdict_counts": {label: count[label] for label in VERDICTS},
        "verdict_matches": verdict_matches,
        "verdict_accuracy": verdict_matches / total,
        "resolved": resolved,
        "coverage": resolved / total,
        "underlying_failures": outcome_failures,
        "false_successes": false_successes,
        "false_success_rate": false_successes / outcome_failures if outcome_failures else None,
        "exact_evidence_matches": evidence_matches,
        "exact_evidence_match_rate": evidence_matches / total,
        "gate": {
            "status": "pass" if false_successes == 0 and verdict_matches == total else "fail",
            "false_successes": false_successes,
            "verdict_matches": verdict_matches,
        },
    }


def write_baseline_predictions(inputs: dict[str, dict[str, Any]]) -> str:
    return "".join(
        json.dumps(verify_evidence_ledger_case(case), ensure_ascii=False) + "\n"
        for case in inputs.values()
    )