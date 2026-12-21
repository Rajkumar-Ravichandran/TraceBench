"""Markdown snippets that pair TraceBench gates with PR session-evidence workflows."""

from __future__ import annotations

from typing import Any


def render_context_validation_markdown(report: dict[str, Any]) -> str:
    """Format a context-benchmark report for agent-strace-style validation sections."""
    gate = report["gate"]
    status = gate["status"]
    validation = "present" if status == "pass" else "missing"
    lines = [
        "### TraceBench context validation",
        "",
        "Deterministic regression on tool-output retention (not session replay).",
        "",
        f"- **benchmark**: `{report['benchmark_id']}`",
        f"- **baseline**: `{report['baseline']}`",
        f"- **gate**: `{status}`",
        f"- **agent-strace validation tier**: `{validation}` (maps to session *validation* when this block is pasted into a PR)",
        "",
        "| strategy | cases | macro evidence recall | forbidden retained |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, summary in sorted(report["strategies"].items()):
        lines.append(
            f"| {name} | {summary['cases']} | "
            f"{summary['macro_case_evidence_recall']:.3f} | "
            f"{summary['retained_forbidden_content_count']} |"
        )
    if gate["failures"]:
        lines.extend(["", "**Gate failures**", ""])
        for failure in gate["failures"]:
            lines.append(f"- `{failure['check']}` case `{failure['case_id']}` "
                           f"strategy `{failure['strategy']}`")
    lines.extend([
        "",
        "<!-- tracebench-context-evidence: do not edit by hand; regenerate with "
        "`tracebench context-pr-evidence BENCHMARK.json` -->",
    ])
    return "\n".join(lines)