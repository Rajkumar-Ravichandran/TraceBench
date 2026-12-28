"""Validate and compare deterministic TraceBench score reports."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import check_json_nesting, reject_duplicate_keys
from .otel import MAX_INPUT_BYTES

_STATUSES = {"pass", "fail", "not_evaluable"}
_MIN_BOOTSTRAP_DRAWS = 100
_MAX_BOOTSTRAP_DRAWS = 100_000
_MAX_BOOTSTRAP_OPERATIONS = 10_000_000


def _validate(report: Any) -> dict[str, Any]:
    if not isinstance(report, dict):
        raise InputError("score report must be a JSON object")
    if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        raise InputError("score report schema_version must be 1")
    suite_id = report.get("suite_id")
    if not isinstance(suite_id, str) or not suite_id.strip():
        raise InputError("score report suite_id must be a non-empty string")
    summary = report.get("summary")
    if not isinstance(summary, dict):
        raise InputError("score report summary must be an object")
    if not isinstance(summary.get("status"), str) or summary["status"] not in {
        "pass",
        "fail",
    }:
        raise InputError("score report summary status must be pass or fail")
    rate = summary.get("pass_rate")
    if (
        isinstance(rate, bool)
        or not isinstance(rate, (int, float))
        or rate < 0
        or rate > 1
        or (isinstance(rate, float) and not math.isfinite(rate))
    ):
        raise InputError(
            "score report summary pass_rate must be finite and between 0 and 1"
        )
    cases = report.get("cases")
    if not isinstance(cases, list):
        raise InputError("score report cases must be an array")
    seen_cases: set[str] = set()
    has_nonpassing_assertion = False
    has_unexpected_case = False
    assertion_count = 0
    passed_count = 0
    for case in cases:
        if not isinstance(case, dict):
            raise InputError("score report case must be an object")
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise InputError("score report case id must be a non-empty string")
        if case_id in seen_cases:
            raise InputError("score report case IDs must be unique")
        seen_cases.add(case_id)
        assertions = case.get("assertions")
        if not isinstance(assertions, list):
            raise InputError("score report assertions must be an array")
        seen_assertions: set[str] = set()
        for assertion in assertions:
            if not isinstance(assertion, dict):
                raise InputError("score report assertion must be an object")
            assertion_id = assertion.get("id")
            if not isinstance(assertion_id, str) or not assertion_id.strip():
                raise InputError("score report assertion id must be a non-empty string")
            if assertion_id in seen_assertions:
                raise InputError(
                    "score report assertion IDs must be unique within each case"
                )
            seen_assertions.add(assertion_id)
            status = assertion.get("status")
            if not isinstance(status, str) or status not in _STATUSES:
                raise InputError("score report assertion status is invalid")
            assertion_type = assertion.get("type")
            if not isinstance(assertion_type, str) or not assertion_type.strip():
                raise InputError(
                    "score report assertion type must be a non-empty string"
                )
        if "unexpected" in case and type(case["unexpected"]) is not bool:
            raise InputError("score report unexpected must be a boolean")
        has_unexpected_case = has_unexpected_case or case.get("unexpected") is True
        assertion_count += len(assertions)
        passed_count += sum(assertion["status"] == "pass" for assertion in assertions)
        has_nonpassing_assertion = has_nonpassing_assertion or any(
            assertion["status"] != "pass" for assertion in assertions
        )
    expected_rate = round(passed_count / assertion_count, 6) if assertion_count else 0.0
    if rate != expected_rate:
        raise InputError("score report summary pass_rate does not match its assertions")
    expected_status = (
        "fail" if has_nonpassing_assertion or has_unexpected_case else "pass"
    )
    if summary["status"] != expected_status:
        raise InputError("score report summary status does not match its case results")
    return report


def load_score_report(path: str | Path) -> dict[str, Any]:
    """Load and validate a score report using TraceBench strict JSON limits."""
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(
                f"score report exceeds the {MAX_INPUT_BYTES}-byte input limit"
            )
        text = raw.decode("utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise InputError(f"cannot load score report: {exc}") from exc
    return _validate(value)


def _side(case: dict[str, Any] | None) -> dict[str, Any] | None:
    if case is None:
        return None
    result: dict[str, Any] = {
        "assertions": [
            {
                key: assertion[key]
                for key in ("id", "type", "status")
                if key in assertion
            }
            for assertion in case["assertions"]
        ]
    }
    if "unexpected" in case:
        result["unexpected"] = case["unexpected"]
    return result


def _case_status(case: dict[str, Any]) -> str:
    if case.get("unexpected") is True:
        return "fail"
    statuses = {assertion["status"] for assertion in case["assertions"]}
    if "fail" in statuses:
        return "fail"
    if not statuses or "not_evaluable" in statuses:
        return "not_evaluable"
    return "pass"


def _percentile(sorted_values: list[float], probability: float) -> float:
    """Return a linearly interpolated percentile from sorted bootstrap values."""
    position = (len(sorted_values) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def _paired_case_bootstrap(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    draws: int,
    seed: int,
) -> dict[str, Any]:
    """Estimate pass-rate sensitivity by resampling shared evaluable cases."""
    before = {case["id"]: case for case in baseline["cases"]}
    after = {case["id"]: case for case in candidate["cases"]}
    shared_ids = before.keys() & after.keys()
    pairs = [
        (_case_status(before[case_id]), _case_status(after[case_id]))
        for case_id in sorted(shared_ids)
    ]
    eligible = [
        (old == "pass", new == "pass")
        for old, new in pairs
        if old != "not_evaluable" and new != "not_evaluable"
    ]
    paired_count = len(eligible)
    result: dict[str, Any] = {
        "method": "paired case bootstrap percentile interval",
        "interval_level": 0.95,
        "draws": draws,
        "seed": seed,
        "paired_cases": paired_count,
        "shared_not_evaluable_cases": len(pairs) - paired_count,
        "unmatched_baseline_cases": len(before.keys() - after.keys()),
        "unmatched_candidate_cases": len(after.keys() - before.keys()),
        "baseline_pass_rate": None,
        "candidate_pass_rate": None,
        "candidate_minus_baseline": None,
        "interval_lower": None,
        "interval_upper": None,
        "interpretation": (
            "Descriptive sensitivity to resampling these shared cases. The interval "
            "does not establish production performance or statistical significance."
        ),
    }
    if paired_count < 2:
        result["unavailable_reason"] = (
            "at least two shared evaluable cases are required"
        )
        return result
    if paired_count * draws > _MAX_BOOTSTRAP_OPERATIONS:
        raise InputError(
            "paired case bootstrap exceeds the 10,000,000 resampling-operation limit"
        )

    baseline_values = [float(old) for old, _ in eligible]
    candidate_values = [float(new) for _, new in eligible]
    baseline_rate = sum(baseline_values) / paired_count
    candidate_rate = sum(candidate_values) / paired_count
    rng = random.Random(seed)
    deltas = []
    for _ in range(draws):
        indices = [rng.randrange(paired_count) for _ in range(paired_count)]
        deltas.append(
            sum(candidate_values[index] - baseline_values[index] for index in indices)
            / paired_count
        )
    deltas.sort()
    result.update(
        {
            "baseline_pass_rate": baseline_rate,
            "candidate_pass_rate": candidate_rate,
            "candidate_minus_baseline": candidate_rate - baseline_rate,
            "interval_lower": _percentile(deltas, 0.025),
            "interval_upper": _percentile(deltas, 0.975),
        }
    )
    return result


def _assertion_changes(
    before: dict[str, Any] | None, after: dict[str, Any] | None
) -> list[dict[str, Any]]:
    old = (
        {assertion["id"]: assertion for assertion in before["assertions"]}
        if before
        else {}
    )
    new = (
        {assertion["id"]: assertion for assertion in after["assertions"]}
        if after
        else {}
    )
    changes = []
    for assertion_id in sorted(old.keys() | new.keys()):
        b, c = old.get(assertion_id), new.get(assertion_id)
        if b is None:
            change = "added"
        elif c is None:
            change = "missing"
        elif b.get("type") != c.get("type"):
            change = "changed"
        elif b["status"] == c["status"]:
            change = "unchanged"
        elif b["status"] == "pass":
            change = "regressed"
        elif c["status"] == "pass":
            change = "improved"
        else:
            change = "changed"
        changes.append(
            {
                "assertion_id": assertion_id,
                "type": (c or b).get("type"),
                "change": change,
                "baseline_status": b.get("status") if b else None,
                "candidate_status": c.get("status") if c else None,
            }
        )
    return changes


def _case_change(
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    assertion_changes: list[dict[str, Any]],
) -> str:
    if before is None:
        return "added"
    if after is None:
        return "missing"
    old_status, new_status = _case_status(before), _case_status(after)
    if old_status == "pass" and new_status != "pass":
        return "regressed"
    if old_status != "pass" and new_status == "pass":
        return "improved"
    unexpected_changed = bool(before.get("unexpected")) != bool(after.get("unexpected"))
    if (
        old_status != new_status
        or unexpected_changed
        or any(item["change"] != "unchanged" for item in assertion_changes)
    ):
        return "changed"
    return "unchanged"


def diff_score_reports(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    bootstrap_draws: int = 2_000,
    seed: int = 42,
) -> dict[str, Any]:
    """Return a privacy-safe score diff with descriptive paired-case uncertainty."""
    if (
        isinstance(bootstrap_draws, bool)
        or not isinstance(bootstrap_draws, int)
        or bootstrap_draws < _MIN_BOOTSTRAP_DRAWS
        or bootstrap_draws > _MAX_BOOTSTRAP_DRAWS
    ):
        raise InputError(
            "bootstrap draws must be an integer between "
            f"{_MIN_BOOTSTRAP_DRAWS} and {_MAX_BOOTSTRAP_DRAWS}"
        )
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise InputError("bootstrap seed must be an integer")
    baseline, candidate = _validate(baseline), _validate(candidate)
    if baseline["suite_id"] != candidate["suite_id"]:
        raise InputError("score reports must use the same suite_id")
    before = {case["id"]: case for case in baseline["cases"]}
    after = {case["id"]: case for case in candidate["cases"]}
    cases = []
    counts = {
        name: 0
        for name in (
            "regressed",
            "improved",
            "unchanged",
            "changed",
            "added",
            "missing",
        )
    }
    for case_id in sorted(before.keys() | after.keys()):
        b, c = before.get(case_id), after.get(case_id)
        assertion_changes = _assertion_changes(b, c)
        change = _case_change(b, c, assertion_changes)
        counts[change] += 1
        cases.append(
            {
                "case_id": case_id,
                "change": change,
                "baseline": _side(b),
                "candidate": _side(c),
                "assertion_changes": assertion_changes,
            }
        )
    return {
        "schema_version": 1,
        "report_type": "score_report_diff",
        "suite_id": baseline["suite_id"],
        "summary": {
            "status": "fail"
            if candidate["summary"]["status"] != "pass"
            or counts["missing"]
            or not candidate["cases"]
            or any(_case_status(case) != "pass" for case in candidate["cases"])
            else "pass",
            "baseline_pass_rate": baseline["summary"]["pass_rate"],
            "candidate_pass_rate": candidate["summary"]["pass_rate"],
            **counts,
            "paired_case_bootstrap": _paired_case_bootstrap(
                baseline, candidate, draws=bootstrap_draws, seed=seed
            ),
        },
        "cases": cases,
    }
