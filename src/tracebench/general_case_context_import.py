"""Import Agent Evaluation Platform GeneralCase JSONL into context-benchmark shape.

Maps `rubric.required_answer_facts` / `forbidden_answer_facts` onto TraceBench
evidence gates (KaelLee335/agent-evaluation-platform General Benchmark Schema v1.0).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import InputError
from .evidence_aware_compress import to_log_dedupe_calls


def load_general_case_jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line_no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise InputError(f"{path}:{line_no}: invalid JSON: {exc.msg}") from exc
        if not isinstance(row, dict):
            raise InputError(f"{path}:{line_no}: expected a JSON object")
        cases.append(_normalize_general_case(row, where=f"{path}:{line_no}"))
        case_id = cases[-1]["case_id"]
        if case_id in seen:
            raise InputError(f"{path}:{line_no}: duplicate case_id {case_id!r}")
        seen.add(case_id)
    if not cases:
        raise InputError(f"{path}: no GeneralCase rows found")
    return cases


def _normalize_general_case(row: dict[str, Any], *, where: str) -> dict[str, Any]:
    if row.get("schema_version") != "1.0":
        raise InputError(f"{where}: schema_version must be '1.0'")
    case_id = row.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise InputError(f"{where}: case_id must be a non-empty string")
    rubric = row.get("rubric")
    if not isinstance(rubric, dict):
        raise InputError(f"{where}: rubric must be an object")
    required = rubric.get("required_answer_facts")
    if not isinstance(required, list) or not required:
        raise InputError(f"{where}: rubric.required_answer_facts must be a non-empty array")
    if any(not isinstance(item, str) or not item.strip() for item in required):
        raise InputError(f"{where}: required_answer_facts must be non-empty strings")
    forbidden = rubric.get("forbidden_answer_facts", [])
    if not isinstance(forbidden, list) or any(
        not isinstance(item, str) or not item.strip() for item in forbidden
    ):
        raise InputError(f"{where}: forbidden_answer_facts must be an array of non-empty strings")
    task = row.get("task")
    if not isinstance(task, str) or not task.strip():
        raise InputError(f"{where}: task must be a non-empty string")
    return {
        "case_id": case_id,
        "task": task.strip(),
        "required_answer_facts": list(required),
        "forbidden_answer_facts": list(forbidden),
    }


def _synthetic_full_answer(case: dict[str, Any]) -> str:
    """Oracle-style answer text with padding so compression gates are non-trivial."""
    facts_block = "\n".join(case["required_answer_facts"])
    padding = (
        "Diagnostic trace: queue=support, retry=0, route=west, cache=hit, "
        "latency=14ms, source=replica, region=us-west.\n"
        "Diagnostic trace: queue=support, retry=0, route=west, cache=hit, "
        "latency=14ms, source=replica, region=us-west."
    )
    return f"{case['task']}\n{facts_block}\n{padding}"


def general_cases_to_context_benchmark(
    cases: list[dict[str, Any]],
    *,
    benchmark_id: str,
) -> dict[str, Any]:
    if not isinstance(benchmark_id, str) or not benchmark_id.strip():
        raise InputError("benchmark_id must be a non-empty string")
    out_cases: list[dict[str, Any]] = []
    for case in cases:
        required = case["required_answer_facts"]
        full_text = _synthetic_full_answer(case)
        context_case: dict[str, Any] = {
            "id": case["case_id"],
            "baseline": "full-output",
            "required_evidence": required,
            "minimum_evidence_recall": {"log-dedupe": 1.0},
            "strategies": {
                "full-output": {"calls": [full_text]},
                "log-dedupe": {"calls": to_log_dedupe_calls(full_text, required)},
            },
        }
        forbidden = case["forbidden_answer_facts"]
        if forbidden:
            context_case["forbidden_content"] = forbidden
            context_case["maximum_forbidden_content"] = {"log-dedupe": 0}
        out_cases.append(context_case)
    return {
        "schema_version": 1,
        "id": benchmark_id,
        "producer": "tracebench.general-case-context-import",
        "cases": out_cases,
    }