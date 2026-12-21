"""Summarize local Hindsight session exports without retaining their text."""

from __future__ import annotations

import html
import json
import math
import random
import statistics
from collections import Counter
from pathlib import Path
from typing import Any

from .errors import InputError
from .jsonutil import (
    DuplicateJSONKeyError,
    JSONNestingError,
    check_json_nesting,
    reject_duplicate_keys,
)

MAX_INPUT_BYTES = 25 * 1024 * 1024
MAX_SESSIONS = 100
MAX_THOUGHTS_PER_SESSION = 10_000
VERDICTS = ("used", "known", "all_clear", "outdated")
OUTCOMES = ("thought", "silent", "repeat", "error", "skipped", "not_checked", "other")
TRIGGERS = ("request", "work", "other")
MEMORY_BINS = ("0", "1", "2-4", "5+", "unknown")
MIN_BOOTSTRAP_SESSIONS = 10


def _count(value: Any, field: str, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise InputError(f"{field} must be an integer of at least {minimum}")
    return value


def _optional_count(value: Any, field: str) -> int | None:
    return None if value is None else _count(value, field)


def _load_session(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise InputError(f"Hindsight session export exceeds {MAX_INPUT_BYTES} bytes")
        text = raw.decode("utf-8")
        check_json_nesting(text)
        value = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except InputError:
        raise
    except JSONNestingError as exc:
        raise InputError(f"Hindsight session export contains {exc}") from exc
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        DuplicateJSONKeyError,
        RecursionError,
    ) as exc:
        raise InputError(f"cannot read Hindsight session export {path}: {exc}") from exc

    if not isinstance(value, dict):
        raise InputError("Hindsight session export must be a JSON object")
    if not isinstance(value.get("session_id"), str) or not value["session_id"].strip():
        raise InputError("Hindsight session export session_id must be a non-empty string")
    thoughts = value.get("thoughts")
    if not isinstance(thoughts, list) or len(thoughts) > MAX_THOUGHTS_PER_SESSION:
        raise InputError(
            f"Hindsight session thoughts must be an array with at most {MAX_THOUGHTS_PER_SESSION} items"
        )
    _optional_count(value.get("thought_count"), "thought_count")
    _optional_count(value.get("checked_count"), "checked_count")
    outcomes = value.get("outcomes", {})
    if outcomes is not None and not isinstance(outcomes, dict):
        raise InputError("Hindsight session outcomes must be an object")
    for label, count in (outcomes or {}).items():
        if not isinstance(label, str):
            raise InputError("Hindsight session outcome labels must be strings")
        _count(count, f"outcome count for {label}")

    for index, thought in enumerate(thoughts, 1):
        if not isinstance(thought, dict):
            raise InputError(f"Hindsight thought {index} must be an object")
        feedback = thought.get("feedback")
        if feedback is not None and (
            not isinstance(feedback, dict) or not isinstance(feedback.get("verdict"), str)
        ):
            raise InputError(f"Hindsight thought {index} feedback must have a string verdict")
        trace = thought.get("trace")
        if trace is None:
            continue
        if not isinstance(trace, dict):
            raise InputError(f"Hindsight thought {index} trace must be an object")
        _optional_count(trace.get("reflect_ms"), f"thought {index} reflect_ms")
        memories = trace.get("memories")
        if memories is not None and not isinstance(memories, list):
            raise InputError(f"Hindsight thought {index} memories must be an array")
        if memories is not None and any(not isinstance(item, dict) for item in memories):
            raise InputError(f"Hindsight thought {index} memory records must be objects")
        steps = trace.get("steps", [])
        if not isinstance(steps, list):
            raise InputError(f"Hindsight thought {index} steps must be an array")
        for step_index, step in enumerate(steps, 1):
            if not isinstance(step, dict):
                raise InputError(f"Hindsight thought {index} step {step_index} must be an object")
            for key in ("ms", "input_tokens", "output_tokens"):
                _optional_count(step.get(key), f"thought {index} step {step_index} {key}")
    return value


def _bucket_memory_count(value: int | None) -> str:
    if value is None:
        return "unknown"
    if value <= 1:
        return str(value)
    if value <= 4:
        return "2-4"
    return "5+"


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _percentile(values: list[int], fraction: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return ordered[index]


def _outcome_bucket(label: str) -> str:
    value = label.strip().lower()
    if value in OUTCOMES:
        return value
    if value.startswith("skipped:"):
        return "skipped"
    if value.startswith("not checked:"):
        return "not_checked"
    return "other"


def _trigger_bucket(value: Any) -> str:
    return value.lower() if isinstance(value, str) and value.lower() in ("request", "work") else "other"


def _session_cluster_bootstrap(
    session_rows: list[dict[str, Any]], *, draws: int, seed: int
) -> dict[str, Any]:
    metric_counts = {
        "feedback_coverage": ("feedback_records", "thought_records"),
        "used_share_of_recognized_feedback": ("used_count", "recognized_feedback_records"),
        "outdated_share_of_recognized_feedback": ("outdated_count", "recognized_feedback_records"),
    }
    metrics: dict[str, Any] = {}
    for name, (numerator_key, denominator_key) in metric_counts.items():
        numerator = sum(row[numerator_key] for row in session_rows)
        denominator = sum(row[denominator_key] for row in session_rows)
        metrics[name] = {
            "estimate": _rate(numerator, denominator),
            "lower_95": None,
            "upper_95": None,
            "valid_draws": 0,
            "status": "not_available",
        }

    result: dict[str, Any] = {
        "method": "session-cluster percentile bootstrap",
        "estimand": "pooled thought-level rates, with session exports as resampling clusters",
        "session_count": len(session_rows),
        "minimum_sessions": MIN_BOOTSTRAP_SESSIONS,
        "draws_requested": draws,
        "seed": seed,
        "metrics": metrics,
        "status": "not_available",
    }
    if len(session_rows) < MIN_BOOTSTRAP_SESSIONS:
        result["reason"] = f"at least {MIN_BOOTSTRAP_SESSIONS} session exports are required"
        return result

    rng = random.Random(seed)
    values: dict[str, list[float]] = {name: [] for name in metric_counts}
    for _ in range(draws):
        sample = rng.choices(session_rows, k=len(session_rows))
        for name, (numerator_key, denominator_key) in metric_counts.items():
            numerator = sum(row[numerator_key] for row in sample)
            denominator = sum(row[denominator_key] for row in sample)
            if denominator:
                values[name].append(numerator / denominator)

    for name, observed in values.items():
        metric = metrics[name]
        metric["valid_draws"] = len(observed)
        if not observed:
            continue
        ordered = sorted(observed)
        metric["lower_95"] = round(ordered[max(0, math.ceil(0.025 * len(ordered)) - 1)], 4)
        metric["upper_95"] = round(ordered[max(0, math.ceil(0.975 * len(ordered)) - 1)], 4)
        metric["status"] = "available"
    result["status"] = (
        "available" if any(item["status"] == "available" for item in metrics.values()) else "not_available"
    )
    if result["status"] == "not_available":
        result["reason"] = "bootstrap draws had no observed denominator for these metrics"
    return result


def _summary(thought_rows: list[dict[str, Any]]) -> dict[str, Any]:
    verdicts = Counter(row["verdict"] for row in thought_rows if row["verdict"] in VERDICTS)
    unrecognized = sum(row["verdict"] == "unrecognized" for row in thought_rows)
    feedback_count = sum(row["verdict"] is not None for row in thought_rows)
    recognized_count = sum(verdicts.values())
    trigger_rows: dict[str, list[dict[str, Any]]] = {key: [] for key in TRIGGERS}
    memory_rows: dict[str, list[dict[str, Any]]] = {key: [] for key in MEMORY_BINS}
    for row in thought_rows:
        trigger_rows[row["trigger"]].append(row)
        if row["verdict"] in VERDICTS:
            memory_rows[row["memory_bin"]].append(row)

    token_totals: dict[str, Any] = {}
    for key in ("input_tokens", "output_tokens"):
        observed = [row[key] for row in thought_rows if row[key] is not None]
        step_count = sum(row["step_count"] for row in thought_rows)
        measured_steps = sum(row[f"{key}_measured_steps"] for row in thought_rows)
        token_totals[key] = {
            "reported_total": sum(observed),
            "thoughts_with_measurements": len(observed),
            "steps_with_measurements": measured_steps,
            "steps_without_measurements": max(0, step_count - measured_steps),
            "complete_for_all_steps": bool(step_count) and measured_steps == step_count,
        }

    latency = [row["reflect_ms"] for row in thought_rows if row["reflect_ms"] is not None]
    return {
        "thought_records": len(thought_rows),
        "feedback_records": feedback_count,
        "recognized_feedback_records": recognized_count,
        "unrecognized_feedback_records": unrecognized,
        "feedback_coverage": _rate(feedback_count, len(thought_rows)),
        "verdict_counts": {key: verdicts[key] for key in VERDICTS},
        "used_share_of_recognized_feedback": _rate(verdicts["used"], recognized_count),
        "outdated_share_of_recognized_feedback": _rate(verdicts["outdated"], recognized_count),
        "trigger_groups": {
            key: {
                "thought_records": len(rows),
                "recognized_feedback_records": sum(row["verdict"] in VERDICTS for row in rows),
                "used_count": sum(row["verdict"] == "used" for row in rows),
                "used_share": _rate(
                    sum(row["verdict"] == "used" for row in rows),
                    sum(row["verdict"] in VERDICTS for row in rows),
                ),
            }
            for key, rows in trigger_rows.items()
        },
        "memory_count_groups": {
            key: {
                "feedback_records": len(rows),
                "used_count": sum(row["verdict"] == "used" for row in rows),
                "outdated_count": sum(row["verdict"] == "outdated" for row in rows),
                "used_share": _rate(
                    sum(row["verdict"] == "used" for row in rows), len(rows)
                ),
            }
            for key, rows in memory_rows.items()
        },
        "reflect_latency_ms": {
            "measured_thoughts": len(latency),
            "missing_thoughts": len(thought_rows) - len(latency),
            "median": statistics.median(latency) if latency else None,
            "p95_nearest_rank": _percentile(latency, 0.95),
            "maximum": max(latency) if latency else None,
        },
        "reported_tokens": token_totals,
        "memory_evidence": {
            "thoughts_with_memory_list": sum(row["memory_count"] is not None for row in thought_rows),
            "thoughts_without_memory_list": sum(row["memory_count"] is None for row in thought_rows),
            "records_in_reported_memory_lists": sum(
                row["memory_count"] for row in thought_rows if row["memory_count"] is not None
            ),
        },
    }


def evaluate_hindsight_sessions(
    paths: list[str | Path], *, bootstrap_draws: int = 2_000, seed: int = 42
) -> dict[str, Any]:
    """Aggregate Hindsight SessionDetail exports without returning source text or IDs."""
    if not paths or len(paths) > MAX_SESSIONS:
        raise InputError(f"provide 1 to {MAX_SESSIONS} Hindsight session export files")
    if isinstance(bootstrap_draws, bool) or not isinstance(bootstrap_draws, int) or bootstrap_draws < 100:
        raise InputError("bootstrap draws must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise InputError("bootstrap seed must be an integer")
    thought_rows: list[dict[str, Any]] = []
    session_rows = []
    aggregate_outcomes = Counter({key: 0 for key in OUTCOMES})
    seen_session_ids: set[str] = set()

    for session_index, path_value in enumerate(paths, 1):
        session = _load_session(Path(path_value))
        session_id = session["session_id"]
        if session_id in seen_session_ids:
            raise InputError("duplicate Hindsight session_id in input exports")
        seen_session_ids.add(session_id)
        session_thoughts = session["thoughts"]
        local_rows = []
        for thought_index, thought in enumerate(session_thoughts, 1):
            feedback = thought.get("feedback")
            verdict = None if feedback is None else feedback["verdict"].strip().lower()
            if verdict is not None and verdict not in VERDICTS:
                verdict = "unrecognized"
            trace = thought.get("trace") or {}
            memories = trace.get("memories")
            steps = trace.get("steps") or []
            measurements: dict[str, int | None] = {}
            measured_steps: dict[str, int] = {}
            for key in ("input_tokens", "output_tokens"):
                values = [
                    step[key]
                    for step in steps
                    if step.get(key) is not None
                ]
                measurements[key] = sum(values) if values else None
                measured_steps[key] = len(values)
            row = {
                "verdict": verdict,
                "trigger": _trigger_bucket(thought.get("trigger")),
                "memory_count": len(memories) if memories is not None else None,
                "memory_bin": _bucket_memory_count(len(memories) if memories is not None else None),
                "reflect_ms": trace.get("reflect_ms"),
                "input_tokens": measurements["input_tokens"],
                "output_tokens": measurements["output_tokens"],
                "input_tokens_measured_steps": measured_steps["input_tokens"],
                "output_tokens_measured_steps": measured_steps["output_tokens"],
                "step_count": len(steps),
            }
            local_rows.append(row)
            thought_rows.append(row)

        for label, count in (session.get("outcomes") or {}).items():
            aggregate_outcomes[_outcome_bucket(label)] += count
        session_rows.append(
            {
                "session": session_index,
                "thought_records": len(session_thoughts),
                "feedback_records": sum(row["verdict"] is not None for row in local_rows),
                "recognized_feedback_records": sum(row["verdict"] in VERDICTS for row in local_rows),
                "used_count": sum(row["verdict"] == "used" for row in local_rows),
                "outdated_count": sum(row["verdict"] == "outdated" for row in local_rows),
                "reported_thought_count": session.get("thought_count"),
                "thought_count_matches_export": (
                    session["thought_count"] == len(session_thoughts)
                    if session.get("thought_count") is not None
                    else None
                ),
                "reported_checked_count": session.get("checked_count"),
            }
        )

    summary = _summary(thought_rows)
    return {
        "schema_version": 1,
        "source": "Hindsight SessionDetail JSON export",
        "sessions": len(session_rows),
        "session_summary": session_rows,
        "summary": summary,
        "session_cluster_bootstrap": _session_cluster_bootstrap(
            session_rows, draws=bootstrap_draws, seed=seed
        ),
        "outcome_counts": {key: aggregate_outcomes[key] for key in OUTCOMES},
        "interpretation": [
            "Verdicts are the agent's reported feedback, not an independent quality label.",
            "Shares are descriptive. They do not show that memory caused a result.",
            "Bootstrap intervals resample session exports, not thought records. They describe this sample and do not estimate variation between users or agents; sessions may share a user or bank.",
            "Token totals include only values reported in thought trace steps. Missing measurements are not estimated.",
            "Reports omit source text, memory text, feedback reasons, session IDs, and document IDs.",
        ],
    }


def render_hindsight_html(report: dict[str, Any]) -> str:
    """Render a self-contained report with no source-session text."""
    summary = report["summary"]
    used = summary["verdict_counts"]["used"]
    outdated = summary["verdict_counts"]["outdated"]
    used_share = summary["used_share_of_recognized_feedback"]
    used_text = "Not measured" if used_share is None else f"{used_share:.1%}"
    latency = summary["reflect_latency_ms"]
    latency_text = "Not measured" if latency["median"] is None else f"{latency['median']:g} ms"
    tokens = summary["reported_tokens"]
    token_text = f"{tokens['input_tokens']['reported_total']:,} input · {tokens['output_tokens']['reported_total']:,} output"
    rows = []
    for verdict in VERDICTS:
        count = summary["verdict_counts"][verdict]
        rows.append(
            f"<tr><th scope=\"row\">{html.escape(verdict.replace('_', ' ').title())}</th>"
            f"<td>{count:,}</td></tr>"
        )
    memory_rows = []
    for group, values in summary["memory_count_groups"].items():
        rate = "Not measured" if values["used_share"] is None else f"{values['used_share']:.1%}"
        memory_rows.append(
            f"<tr><th scope=\"row\">{html.escape(group)}</th>"
            f"<td>{values['feedback_records']:,}</td><td>{values['used_count']:,}</td>"
            f"<td>{values['outdated_count']:,}</td><td>{rate}</td></tr>"
        )
    trigger_rows = []
    for trigger, values in summary["trigger_groups"].items():
        rate = "Not measured" if values["used_share"] is None else f"{values['used_share']:.1%}"
        trigger_rows.append(
            f"<tr><th scope=\"row\">{html.escape(trigger.title())}</th>"
            f"<td>{values['thought_records']:,}</td>"
            f"<td>{values['recognized_feedback_records']:,}</td>"
            f"<td>{values['used_count']:,}</td><td>{rate}</td></tr>"
        )
    outcome_rows = [
        f"<tr><th scope=\"row\">{html.escape(outcome.replace('_', ' ').title())}</th>"
        f"<td>{report['outcome_counts'][outcome]:,}</td></tr>"
        for outcome in OUTCOMES
    ]
    bootstrap = report["session_cluster_bootstrap"]
    bootstrap_labels = {
        "feedback_coverage": "Feedback coverage",
        "used_share_of_recognized_feedback": "Used share of recognized feedback",
        "outdated_share_of_recognized_feedback": "Outdated share of recognized feedback",
    }
    bootstrap_rows = []
    for key, label in bootstrap_labels.items():
        metric = bootstrap["metrics"][key]
        estimate = "Not measured" if metric["estimate"] is None else f"{metric['estimate']:.1%}"
        interval = (
            f"{metric['lower_95']:.1%}–{metric['upper_95']:.1%}"
            if metric["status"] == "available"
            else "Not available"
        )
        bootstrap_rows.append(
            f"<tr><th scope=\"row\">{label}</th><td>{estimate}</td>"
            f"<td>{interval}</td><td>{metric['valid_draws']:,}</td></tr>"
        )
    session_rows = []
    for row in report["session_summary"]:
        match_state = (
            "Not reported"
            if row["thought_count_matches_export"] is None
            else "Match"
            if row["thought_count_matches_export"]
            else "Mismatch"
        )
        reported_count = row["reported_thought_count"]
        reported_text = "—" if reported_count is None else f"{reported_count:,}"
        session_rows.append(
            f"<tr><th scope=\"row\">Session {row['session']}</th>"
            f"<td>{row['thought_records']:,}</td><td>{reported_text}</td><td>{match_state}</td>"
            f"<td>{row['feedback_records']:,}</td><td>{row['used_count']:,}</td>"
            f"<td>{row['outdated_count']:,}</td></tr>"
        )
    caveats = "".join(f"<li>{html.escape(item)}</li>" for item in report["interpretation"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hindsight session review</title>
<style>
:root{{color-scheme:light;--ink:#17231d;--muted:#53665b;--line:#d7e2d9;--green:#176b45;--wash:#f2f7f3}}
*{{box-sizing:border-box}}body{{margin:0;background:#f8faf8;color:var(--ink);font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{max-width:980px;margin:0 auto;padding:40px 22px 56px}}h1{{margin:0;font-size:clamp(2rem,5vw,3.2rem);letter-spacing:-.04em}}
.lead{{max-width:680px;color:var(--muted);margin:.6rem 0 28px}}.cards{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}}
.card,section{{background:white;border:1px solid var(--line);border-radius:16px}}.card{{padding:18px}}.card span{{display:block;color:var(--muted);font-size:.85rem}}.card strong{{display:block;font-size:1.55rem;margin-top:7px;color:var(--green)}}
section{{margin-top:18px;padding:20px}}h2{{font-size:1.15rem;margin:0 0 12px}}table{{width:100%;border-collapse:collapse;text-align:left}}th,td{{padding:10px 8px;border-bottom:1px solid var(--line)}}thead th{{color:var(--muted);font-weight:600}}tbody tr:last-child th,tbody tr:last-child td{{border-bottom:0}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}.note{{color:var(--muted);font-size:.92rem}}ul{{padding-left:22px;margin:6px 0 0}}li+li{{margin-top:6px}}
@media(max-width:700px){{.cards{{grid-template-columns:repeat(2,minmax(0,1fr))}}.grid{{grid-template-columns:1fr}}main{{padding-top:26px}}}}
</style></head><body><main>
<h1>Hindsight session review</h1>
<p class="lead">A local summary of agent feedback and recorded memory activity. It does not send session data to a service.</p>
<div class="cards">
<div class="card"><span>Session exports</span><strong>{report['sessions']:,}</strong></div>
<div class="card"><span>Thought records</span><strong>{summary['thought_records']:,}</strong></div>
<div class="card"><span>Used share of reviewed feedback</span><strong>{used_text}</strong></div>
<div class="card"><span>Median reflect time</span><strong>{latency_text}</strong></div>
</div>
<div class="grid">
<section><h2>Agent feedback</h2><table><thead><tr><th>Verdict</th><th>Count</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<p class="note">{used:,} used and {outdated:,} outdated verdicts. Rates use recognized feedback only.</p></section>
<section><h2>Reported token use</h2><p><strong>{token_text}</strong></p>
<p class="note">Token values come from thought trace steps. Input steps measured: {tokens['input_tokens']['steps_with_measurements']:,}; output steps measured: {tokens['output_tokens']['steps_with_measurements']:,}. No token estimate is added.</p>
<p class="note">Reflect time: {latency['measured_thoughts']:,} measured thoughts; p95 nearest rank: {html.escape(str(latency['p95_nearest_rank']))} ms.</p></section>
</div>
<section><h2>Feedback by retrieved memory count</h2><table><thead><tr><th>Memories</th><th>Reviewed</th><th>Used</th><th>Outdated</th><th>Used share</th></tr></thead><tbody>{''.join(memory_rows)}</tbody></table>
<p class="note">This grouping is descriptive. It does not show that a larger memory set improves or harms an answer.</p></section>
<div class="grid">
<section><h2>Feedback by trigger</h2><table><thead><tr><th>Trigger</th><th>Thoughts</th><th>Reviewed</th><th>Used</th><th>Used share</th></tr></thead><tbody>{''.join(trigger_rows)}</tbody></table></section>
<section><h2>Reported session outcomes</h2><table><thead><tr><th>Outcome</th><th>Count</th></tr></thead><tbody>{''.join(outcome_rows)}</tbody></table></section>
</div>
<section><h2>Session summary</h2><table><thead><tr><th>Export</th><th>Thought records</th><th>Reported thoughts</th><th>Count check</th><th>Feedback</th><th>Used</th><th>Outdated</th></tr></thead><tbody>{''.join(session_rows)}</tbody></table></section>
<section><h2>Session-level uncertainty</h2><p class="note">Method: {html.escape(bootstrap['method'])}. The bootstrap resamples whole session exports. At least {bootstrap['minimum_sessions']} sessions are required. These intervals describe the selected sessions, not independent users or causal effects. Sessions can share a user or memory bank.</p><table><thead><tr><th>Measure</th><th>Estimate</th><th>95% interval</th><th>Valid draws</th></tr></thead><tbody>{''.join(bootstrap_rows)}</tbody></table>{f'<p class="note">{html.escape(bootstrap["reason"])}</p>' if bootstrap.get('reason') else ''}</section>
<section><h2>How to read this report</h2><ul>{caveats}</ul></section>
</main></body></html>
"""
