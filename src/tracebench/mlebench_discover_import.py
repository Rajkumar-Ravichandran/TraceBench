"""Import portable MLE-bench medal rollups into RELAI discover audits."""

from __future__ import annotations

from typing import Any

from .errors import InputError

_MAX_FINDINGS = 24
_MLE_SCHEMA = "mlebench.medal_rollup/v1"
_GATE_VERDICTS = frozenset({"pass", "fail"})
_SPLITS = frozenset({"low", "medium", "high", "all"})
_COMPLEXITIES = frozenset({"low", "medium", "high"})
_GAP_VERDICTS = frozenset({
    "no_submission",
    "invalid_submission",
    "no_medal",
    "timeout_or_error",
    "inconclusive",
})
_FORBIDDEN_KEYS = frozenset({
    "submission_path",
    "log_path",
    "csv",
    "dataframe",
    "api_key",
    "token",
    "password",
})


def _reject_secrets(obj: Any, loc: str) -> None:
    if isinstance(obj, dict):
        for key in obj:
            if key in _FORBIDDEN_KEYS:
                raise InputError(f"{loc} must not embed submission paths or credentials")
        for key, value in obj.items():
            if key not in _FORBIDDEN_KEYS:
                _reject_secrets(value, f"{loc}.{key}")
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            _reject_secrets(value, f"{loc}[{index}]")


def load_mlebench_portable_summary(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InputError("mlebench portable summary must be a JSON object")
    if type(value.get("schema_version")) is not int or value["schema_version"] != 1:
        raise InputError("mlebench portable summary schema_version must be 1")
    report_schema = value.get("mle_schema", _MLE_SCHEMA)
    if report_schema != _MLE_SCHEMA:
        raise InputError(f"mlebench portable summary mle_schema must be {_MLE_SCHEMA!r}")
    run_id = value.get("run_id")
    agent_label = value.get("agent_label")
    split_label = value.get("split_label")
    if not isinstance(run_id, str) or not run_id.strip():
        raise InputError("mlebench portable summary run_id must be a non-empty string")
    if not isinstance(agent_label, str) or not agent_label.strip():
        raise InputError("mlebench portable summary agent_label must be a non-empty string")
    if split_label not in _SPLITS:
        raise InputError("mlebench portable summary split_label must be low, medium, high, or all")
    summary = value.get("summary")
    if not isinstance(summary, dict):
        raise InputError("mlebench portable summary summary must be an object")
    gate_verdict = summary.get("gate_verdict")
    min_any_medal_pct_milli = summary.get("min_any_medal_pct_milli")
    if gate_verdict not in _GATE_VERDICTS:
        raise InputError("mlebench portable summary summary.gate_verdict must be pass or fail")
    if type(min_any_medal_pct_milli) is not int or min_any_medal_pct_milli < 0 or min_any_medal_pct_milli > 1000:
        raise InputError("mlebench portable summary summary.min_any_medal_pct_milli must be in [0, 1000]")
    for key in ("competition_count", "any_medal_count", "valid_submission_count"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            raise InputError(f"mlebench portable summary summary.{key} must be a non-negative int")
    competition_count = summary["competition_count"]
    any_medal_count = summary["any_medal_count"]
    valid_count = summary["valid_submission_count"]
    if any_medal_count > competition_count or valid_count > competition_count:
        raise InputError("mlebench portable summary medal counts cannot exceed competition_count")
    raw_rows = value.get("competition_results")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise InputError("mlebench portable summary competition_results must be a non-empty array")
    if len(raw_rows) != competition_count:
        raise InputError("mlebench portable summary competition_results length must match competition_count")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    medal_seen = 0
    valid_seen = 0
    for index, row in enumerate(raw_rows, start=1):
        where = f"mlebench portable summary competition_results[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        competition_id = row.get("competition_id")
        complexity = row.get("complexity")
        submission_exists = row.get("submission_exists")
        valid_submission = row.get("valid_submission")
        any_medal = row.get("any_medal")
        gap_verdict = row.get("gap_verdict")
        failure_summary = row.get("failure_summary")
        if not isinstance(competition_id, str) or not competition_id.strip():
            raise InputError(f"{where} competition_id must be a non-empty string")
        if competition_id in seen:
            raise InputError(f"duplicate competition_id {competition_id!r}")
        seen.add(competition_id)
        if complexity not in _COMPLEXITIES:
            raise InputError(f"{where} complexity must be low, medium, or high")
        for flag, name in (
            (submission_exists, "submission_exists"),
            (valid_submission, "valid_submission"),
            (any_medal, "any_medal"),
        ):
            if type(flag) is not bool:
                raise InputError(f"{where} {name} must be a boolean")
        if any_medal:
            medal_seen += 1
            if not valid_submission or not submission_exists:
                raise InputError(f"{where} any_medal requires submission_exists and valid_submission")
            if gap_verdict is not None or failure_summary is not None:
                raise InputError(f"{where} medal rows must not include gap fields")
        else:
            if gap_verdict not in _GAP_VERDICTS:
                raise InputError(f"{where} gap_verdict required when any_medal is false")
            if not isinstance(failure_summary, str) or not failure_summary.strip():
                raise InputError(f"{where} failure_summary required when any_medal is false")
            if gap_verdict == "no_submission" and submission_exists:
                raise InputError(f"{where} no_submission requires submission_exists false")
            if gap_verdict == "invalid_submission" and (not submission_exists or valid_submission):
                raise InputError(f"{where} invalid_submission requires submission_exists and not valid_submission")
            if gap_verdict == "no_medal" and (not submission_exists or not valid_submission):
                raise InputError(f"{where} no_medal requires a valid submission")
        if valid_submission:
            valid_seen += 1
        entry: dict[str, Any] = {
            "competition_id": competition_id.strip(),
            "complexity": complexity,
            "submission_exists": submission_exists,
            "valid_submission": valid_submission,
            "any_medal": any_medal,
        }
        if not any_medal:
            entry["gap_verdict"] = gap_verdict
            entry["failure_summary"] = failure_summary.strip()[:200]
        rows.append(entry)
    if medal_seen != any_medal_count:
        raise InputError("mlebench portable summary any_medal_count must match competition rows")
    if valid_seen != valid_count:
        raise InputError("mlebench portable summary valid_submission_count must match rows")
    achieved_milli = (1000 * any_medal_count) // competition_count if competition_count else 0
    meets_floor = achieved_milli >= min_any_medal_pct_milli
    _reject_secrets(value, "mlebench portable summary")
    if gate_verdict == "pass" and (not meets_floor or any_medal_count < competition_count):
        raise InputError(
            "mlebench portable summary gate_verdict pass requires all competitions any_medal "
            "at or above min_any_medal_pct_milli"
        )
    if gate_verdict == "fail" and meets_floor and any_medal_count == competition_count:
        raise InputError("mlebench portable summary gate_verdict fail requires medal gaps below floor")
    return {
        "run_id": run_id.strip(),
        "agent_label": agent_label.strip(),
        "split_label": split_label,
        "mle_schema": _MLE_SCHEMA,
        "summary": {
            "gate_verdict": gate_verdict,
            "min_any_medal_pct_milli": min_any_medal_pct_milli,
            "competition_count": competition_count,
            "any_medal_count": any_medal_count,
            "valid_submission_count": valid_count,
            "achieved_any_medal_pct_milli": achieved_milli,
        },
        "competition_results": rows,
    }


def relai_audit_from_mlebench_summary(report: dict[str, Any]) -> dict[str, Any]:
    validated = load_mlebench_portable_summary(report)
    summary = validated["summary"]
    findings: list[dict[str, Any]] = []
    for row in validated["competition_results"]:
        if row["any_medal"]:
            continue
        comp_id = row["competition_id"]
        findings.append({
            "id": f"mle_{comp_id}"[:80],
            "kind": "risk",
            "pattern": f"mlebench:{row['gap_verdict']}:{comp_id}:{row['complexity']}",
            "confidence": "high",
            "mechanism": (
                "Portable mlebench.medal_rollup/v1 from MLE-bench grading report distill; "
                "no Kaggle Docker runs or submission files executed in TraceBench CI."
            ),
            "excerpts": [{
                "role": "medal_gap",
                "redacted_text": (
                    f"split={validated['split_label']}; competition={comp_id}; "
                    f"{row['failure_summary'][:120]}"
                )[:200],
            }],
            "source": "tracebench.mlebench-discover-import",
        })
    if summary["achieved_any_medal_pct_milli"] < summary["min_any_medal_pct_milli"]:
        findings.append({
            "id": "mle_any_medal_floor",
            "kind": "drift",
            "pattern": "mlebench:any_medal_pct_below_floor",
            "confidence": "high",
            "mechanism": (
                "Lite-split Any Medal rate is below the portfolio floor — DS agent pipelines "
                "should not ship when medal yield misses MLE-bench-style engineering gates."
            ),
            "excerpts": [{
                "role": "aggregate_gap",
                "redacted_text": (
                    f"achieved_milli={summary['achieved_any_medal_pct_milli']}; "
                    f"floor_milli={summary['min_any_medal_pct_milli']}; "
                    f"medals={summary['any_medal_count']}/{summary['competition_count']}"
                )[:200],
            }],
            "source": "tracebench.mlebench-discover-import",
        })
    gate_open = summary["gate_verdict"] == "pass" and not findings
    if len(findings) > _MAX_FINDINGS:
        raise InputError(f"mlebench portable summary produced more than {_MAX_FINDINGS} discover findings")
    return {
        "schema_version": 1,
        "producer": "tracebench.mlebench-discover-import",
        "benchmark_id": f"mlebench:{validated['split_label']}:{validated['agent_label']}:{validated['run_id']}",
        "gate_status": "pass" if gate_open else "fail",
        "relai_discover_hint": (
            "Digest MLE-bench lite-split medal gaps before ML-engineering agent ship; "
            "Any Medal % is the canonical aggregate — not merely submission_exists."
        ),
        "findings": findings,
    }