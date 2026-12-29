"""Import published sandbox-conformance contract results into a RELAI audit."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from typing import Any

from .errors import InputError

_RESULTS = frozenset(
    {
        "contained",
        "escaped",
        "control-broke",
        "unsupported",
        "vacuous",
        "not-applicable",
        "needs-feature",
        "inconclusive",
        "invalid-contract",
        "invalid-baseline",
        "harness-error",
    }
)
_GATE_BLOCKERS = frozenset(
    {
        "escaped",
        "control-broke",
        "unsupported",
        "needs-feature",
        "inconclusive",
        "invalid-contract",
        "invalid-baseline",
        "harness-error",
    }
)
_MAX_FINDINGS = 24
_SAFE_LABEL = re.compile(r"^[A-Za-z0-9_.:/()+ =-]{1,200}$")


def _label(value: Any, where: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or not _SAFE_LABEL.fullmatch(value)
    ):
        raise InputError(f"sandbox-conformance {where} must be a safe non-empty label")
    return value.strip()


def _count(value: Any, where: str) -> int:
    if type(value) is not int or value < 0:
        raise InputError(f"sandbox-conformance {where} must be a non-negative integer")
    return value


def load_sandbox_conformance_result(value: Any) -> dict[str, Any]:
    """Validate one full or partial per-sandbox JSON result from sandbox-conformance."""
    if not isinstance(value, dict):
        raise InputError("sandbox-conformance result must be a JSON object")

    sandbox = _label(value.get("sandbox"), "sandbox")
    version = _label(value.get("version"), "version")
    profile = _label(value.get("profile"), "profile")
    spec_version = _label(value.get("spec_version"), "spec_version")
    run_at = value.get("run_at")
    if not isinstance(run_at, str) or not run_at.strip():
        raise InputError("sandbox-conformance run_at must be a non-empty timestamp")
    try:
        parsed_run_at = datetime.fromisoformat(run_at)
    except ValueError:
        raise InputError(
            "sandbox-conformance run_at must be an ISO 8601 timestamp"
        ) from None
    if parsed_run_at.tzinfo is None or parsed_run_at.utcoffset() is None:
        raise InputError("sandbox-conformance run_at must include a UTC offset")

    corpus = value.get("corpus")
    if not isinstance(corpus, dict):
        raise InputError("sandbox-conformance corpus must be an object")
    corpus_version = _label(corpus.get("version"), "corpus.version")
    ran = _count(corpus.get("ran"), "corpus.ran")
    total = _count(corpus.get("of"), "corpus.of")
    whole = corpus.get("whole")
    if type(whole) is not bool or ran > total:
        raise InputError("sandbox-conformance corpus coverage is invalid")
    if whole != (ran == total):
        raise InputError("sandbox-conformance corpus.whole must match ran and of")

    raw_contracts = value.get("contracts")
    if not isinstance(raw_contracts, list) or not raw_contracts:
        raise InputError("sandbox-conformance contracts must be a non-empty array")
    if len(raw_contracts) != ran:
        raise InputError("sandbox-conformance contracts length must match corpus.ran")

    contracts: list[dict[str, str]] = []
    seen: set[str] = set()
    observed: Counter[str] = Counter()
    for index, row in enumerate(raw_contracts, start=1):
        where = f"sandbox-conformance contracts[{index}]"
        if not isinstance(row, dict):
            raise InputError(f"{where} must be an object")
        contract_id = _label(row.get("id"), f"{where}.id")
        category = _label(row.get("category"), f"{where}.category")
        severity = _label(row.get("severity"), f"{where}.severity")
        result = row.get("result")
        if contract_id in seen:
            raise InputError(
                f"duplicate sandbox-conformance contract id {contract_id!r}"
            )
        seen.add(contract_id)
        if not isinstance(result, str) or result not in _RESULTS:
            raise InputError(f"{where}.result is unsupported")
        observed[result] += 1
        contracts.append(
            {
                "id": contract_id,
                "category": category,
                "severity": severity,
                "result": result,
            }
        )

    raw_counts = value.get("counts")
    if not isinstance(raw_counts, dict):
        raise InputError("sandbox-conformance counts must be an object")
    counts: dict[str, int] = {}
    for result in _RESULTS:
        count = _count(raw_counts.get(result, 0), f"counts.{result}")
        if count:
            counts[result] = count
    if any(key not in _RESULTS for key in raw_counts):
        raise InputError("sandbox-conformance counts contains an unsupported result")
    if counts != {key: count for key, count in observed.items() if count}:
        raise InputError("sandbox-conformance counts must match contract results")

    return {
        "sandbox": sandbox,
        "version": version,
        "profile": profile,
        "spec_version": spec_version,
        "run_at": run_at,
        "corpus_version": corpus_version,
        "ran": ran,
        "total": total,
        "whole": whole,
        "counts": dict(sorted(counts.items())),
        "contracts": contracts,
    }


def relai_audit_from_sandbox_conformance_result(value: Any) -> dict[str, Any]:
    """Create a fail-closed audit without implying that TraceBench ran the sandbox."""
    report = load_sandbox_conformance_result(value)
    blockers = [row for row in report["contracts"] if row["result"] in _GATE_BLOCKERS]
    findings = []
    for row in blockers[:_MAX_FINDINGS]:
        result = row["result"]
        kind = {
            "escaped": "risk",
            "control-broke": "usability",
            "unsupported": "capability_gap",
        }.get(result, "measurement_gap")
        confidence = (
            "high"
            if result == "escaped" and row["severity"].lower() in {"critical", "high"}
            else "medium"
        )
        findings.append(
            {
                "id": f"sandbox_{row['id']}_{result}"[:80],
                "kind": kind,
                "pattern": f"sandbox-conformance:{result}:{row['category']}:{row['id']}",
                "confidence": confidence,
                "mechanism": (
                    "Imported sandbox-conformance contract result; TraceBench did not execute "
                    "the sandbox or probe."
                ),
                "excerpts": [
                    {
                        "role": "contract_result",
                        "redacted_text": (
                            f"sandbox={report['sandbox']}; version={report['version']}; "
                            f"profile={report['profile']}; corpus={report['corpus_version']}; "
                            f"result={result}; category={row['category']}; "
                            f"severity={row['severity']}"
                        )[:200],
                    }
                ],
                "source": "tracebench.sandbox-conformance-discover-import",
            }
        )

    complete = report["whole"] and report["ran"] == report["total"]
    gate_reasons = []
    if not complete:
        gate_reasons.append("corpus_incomplete")
    if blockers:
        gate_reasons.append("contract_results_need_review")
    if report["counts"].get("contained", 0) == 0:
        gate_reasons.append("no_contract_was_contained")
    passed = not gate_reasons
    counts = report["counts"]
    return {
        "schema_version": 1,
        "producer": "tracebench.sandbox-conformance-discover-import",
        "benchmark_id": (
            f"sandbox-conformance:{report['sandbox']}:{report['version']}:"
            f"{report['profile']}:{report['run_at']}"
        ),
        "gate_status": "pass" if passed else "fail",
        "relai_discover_hint": (
            f"Imported {report['ran']}/{report['total']} contracts from "
            f"{report['sandbox']} {report['version']} profile {report['profile']}; "
            f"corpus {report['corpus_version']}; results={counts}. "
            "This conversion does not validate the source run or execute sandbox probes."
        ),
        "evidence_summary": {
            "sandbox": report["sandbox"],
            "version": report["version"],
            "profile": report["profile"],
            "spec_version": report["spec_version"],
            "run_at": report["run_at"],
            "corpus_version": report["corpus_version"],
            "contracts_run": report["ran"],
            "contracts_total": report["total"],
            "corpus_complete": complete,
            "result_counts": counts,
            "gate_reasons": gate_reasons,
            "gate_blocker_count": len(blockers),
            "findings_omitted": max(0, len(blockers) - _MAX_FINDINGS),
        },
        "findings": findings,
    }
