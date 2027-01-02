"""Command line interface for local trace validation and regression checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .abstain_discover_import import relai_audit_from_abstain_summary
from .acg_discover_import import relai_audit_from_acg_summary
from .aec_discover_import import relai_audit_from_aec_bundle
from .teb_discover_import import relai_audit_from_teb_summary
from .agent_crop_discover_import import relai_audit_from_agent_crop_events
from .agent_skills_eval_discover_import import relai_audit_from_agent_skills_eval_report
from .archive_benchmark import evaluate_archive_benchmark, render_archive_html
from .autofa_discover_import import relai_audit_from_autofa_discover
from .browsecomp_discover_import import relai_audit_from_browsecomp_summary
from .claw_eval_discover_import import relai_audit_from_claw_eval_summary
from .cloudflare_security_audit_import import (
    MAX_REPORT_BYTES,
    relai_audit_from_cloudflare_security_findings,
)
from .context_benchmark import evaluate_benchmark, load_benchmark, render_context_html
from .context_mode_report import evaluate_context_mode_report, render_context_mode_html
from .dab_discover_import import relai_audit_from_dab_summary
from .discover_ship_receipt import grade_relai_discover_for_ship
from .errors import InputError, TraceBenchError
from .evaluate import capabilities, compare, evaluate_file, load_suite
from .evalview_discover_import import relai_audit_from_evalview_diff
from .evidence_aware_compress import augment_benchmark_with_log_dedupe
from .evidence_ledger import (
    load_jsonl_rows,
    score_evidence_ledger_predictions,
    write_baseline_predictions,
)
from .freehand_session_report import (
    evaluate_freehand_session,
    render_freehand_session_html,
)
from .frontier_harness_discover_import import relai_audit_from_frontier_harness_summary
from .gcpu_branch_benchmark import (
    evaluate_gcpu_branch_results,
    load_gcpu_branch_results,
    render_gcpu_branch_html,
)
from .general_case_context_import import (
    general_cases_to_context_benchmark,
    load_general_case_jsonl,
)
from .harbor_paired_import import harbor_paired_to_harness_benchmark
from .harbor_run_discover_import import relai_audit_from_harbor_run_summary
from .inspect_eval_discover_import import relai_audit_from_inspect_run_summary
from .bloom_rollout_discover_import import relai_audit_from_bloom_run_summary
from .harness_eval_verdict_discover_import import relai_audit_from_harness_eval_verdict
from .langextract_discover_import import relai_audit_from_langextract_run_summary
from .harness2_import import (
    harness2_manifest_template,
    harness2_summaries_to_sequence_benchmark,
    load_harness2_native_inputs,
    load_harness2_summaries,
)
from .harness_benchmark import (
    evaluate_harness_benchmark,
    load_harness_benchmark,
    render_harness_html,
    validate_harness_benchmark,
)
from .hindsight_benchmark_report import (
    evaluate_hindsight_benchmark,
    render_hindsight_benchmark_html,
)
from .hindsight_session_report import (
    evaluate_hindsight_sessions,
    render_hindsight_html,
)
from .jsonutil import DuplicateJSONKeyError, reject_duplicate_keys
from .mcpmark_discover_import import relai_audit_from_mcpmark_report
from .noca_import import noca_to_atif
from .openai_outcomes import summarize_openai_outcomes
from .otel import load_trace_file
from .otel_evaluations import summarize_evaluation_events
from .otel_evaluation_export import export_score_report
from .otel_genai_metrics import summarize_genai_metrics
from .pr_evidence import render_context_validation_markdown
from .privacy import redact
from .relai_export import export_relai_trace_audit
from .report import write_atomic, write_html, write_json, write_junit
from .report_diff import diff_score_reports, load_score_report
from .retrieval_benchmark import (
    evaluate_retrieval_benchmark,
    load_retrieval_benchmark,
    load_retrieval_results,
    render_retrieval_html,
)
from .review_benchmark import (
    evaluate_review_benchmark,
    import_open_code_review_report,
    load_review_benchmark,
    load_review_results,
    render_review_benchmark_html,
)
from .review_trajectory import load_review_trajectory, render_review_trajectory_html
from .rsi_eval_discover_import import relai_audit_from_rsi_eval_summary
from .resolvelab_discover_import import relai_audit_from_resolvelab_summary
from .tracely_discover_import import relai_audit_from_tracely_gate
from .tracerecheck_discover_import import relai_audit_from_tracerecheck_recheck
from .sanityharness_discover_import import relai_audit_from_sanityharness_summary
from .scbench_trajectory import load_scbench_trajectory, render_scbench_trajectory_html
from .sequential_harness_benchmark import (
    evaluate_sequential_harness_benchmark,
    load_sequential_harness_benchmark,
    render_sequential_harness_html,
)
from .skillevaluator_discover_import import relai_audit_from_skillevaluator_summary
from .skillgrade_discover_import import relai_audit_from_skillgrade_summary
from .tau2_discover_import import relai_audit_from_tau2_run_summary
from .tinman_openclaw_discover_import import relai_audit_from_tinman_openclaw_report
from .triage import render_triage_html, triage_comparisons
from .verdict_discover_import import relai_audit_from_verdict_summary
from .worktree_audit import audit_worktrees
from .worktree_plan import audit_worktree_plan


def _same_path(first: Path, second: Path) -> bool:
    try:
        return first.samefile(second)
    except (OSError, RuntimeError):
        return first.resolve() == second.resolve()


def _reject_non_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON numeric constant: {value}")


def _validate_output_paths(
    json_path: Path | None,
    html_path: Path | None,
    junit_path: Path | None,
    inputs: dict[str, Path],
) -> None:
    outputs = [("JSON", json_path), ("HTML", html_path), ("JUnit XML", junit_path)]
    selected = [(label, path) for label, path in outputs if path is not None]
    for index, (first_label, first_path) in enumerate(selected):
        for second_label, second_path in selected[index + 1:]:
            if _same_path(first_path, second_path):
                raise InputError(f"{first_label} and {second_label} report outputs must be different files")
    for output_label, output_path in selected:
        for input_label, input_path in inputs.items():
            if _same_path(output_path, input_path):
                raise InputError(f"{output_label} report output would overwrite input {input_label}")
    for output_label, output_path in selected:
        try:
            if output_path.is_symlink():
                raise InputError(
                    f"{output_label} report output must not be a symlink: {output_path}"
                )
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if output_path.is_dir():
                raise InputError(f"cannot write {output_label} report {output_path}: Is a directory")
        except OSError as exc:
            reason = exc.strerror or "filesystem error"
            raise InputError(f"cannot write {output_label} report {output_path}: {reason}") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tracebench",
        description="Evaluate saved OTLP, MLflow, ATIF, or AG-UI traces offline.",
    )
    parser.add_argument("--version", action="version", version=f"tracebench {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser(
        "validate", help="validate an OTLP, MLflow, ATIF v2, or AG-UI trace export"
    )
    validate.add_argument("traces", type=Path)

    noca_import = commands.add_parser(
        "noca-import",
        help="convert NOCA task events to privacy-minimized ATIF v2 trajectories",
    )
    noca_import.add_argument("events", type=Path)
    noca_import.add_argument("--case-id", required=True)
    noca_import.add_argument(
        "--task-id", help="check the task ID in supplied NOCA export files"
    )
    noca_import.add_argument(
        "--result", type=Path, help="optional terminal JSON output from noca task result"
    )
    noca_import.add_argument("--atif-out", type=Path, required=True)

    evaluation_events = commands.add_parser(
        "evaluation-events",
        help="summarize recorded OpenTelemetry GenAI evaluation result log events",
    )
    evaluation_events.add_argument("logs", type=Path)
    evaluation_events.add_argument("--json-out", type=Path)

    genai_metrics = commands.add_parser(
        "genai-token-metrics",
        aliases=["genai-metrics"],
        help="summarize current OpenTelemetry GenAI metric data points",
    )
    genai_metrics.add_argument("metrics", type=Path)
    genai_metrics.add_argument("--json-out", type=Path)

    evaluation_events_export = commands.add_parser(
        "evaluation-events-export",
        help="export a TraceBench score report as OTLP GenAI evaluation log events",
    )
    evaluation_events_export.add_argument("report", type=Path)
    evaluation_events_export.add_argument("--otlp-out", type=Path, required=True)

    openai_outcomes = commands.add_parser(
        "openai-outcomes",
        help="summarize saved OpenAI Agents API outcome-evaluation events",
    )
    openai_outcomes.add_argument("events", type=Path)
    openai_outcomes.add_argument("--json-out", type=Path)
    openai_outcomes.add_argument(
        "--fail-on-incomplete",
        action="store_true",
        help="return non-zero when the last outcome evaluation failed or was interrupted",
    )

    commands.add_parser(
        "capabilities",
        help="print machine-readable suite assertion types, fields, and evidence limits",
    )

    worktree_audit = commands.add_parser(
        "worktree-audit",
        help="compare a worker manifest with registered Git worktrees",
    )
    worktree_audit.add_argument("manifest", type=Path)
    worktree_audit.add_argument("--repo", type=Path, help="repository path override")
    worktree_audit.add_argument("--json-out", type=Path)

    worktree_plan = commands.add_parser(
        "worktree-plan",
        help="check planned worker write scopes before parallel work",
    )
    worktree_plan.add_argument("manifest", type=Path)
    worktree_plan.add_argument("--json-out", type=Path)
    worktree_plan.add_argument(
        "--fail-on-overlap",
        action="store_true",
        help="return non-zero when the plan has overlapping worker scopes",
    )

    validate_suite = commands.add_parser("validate-suite", help="validate an evaluation suite")
    validate_suite.add_argument("suite", type=Path)

    skill_audit_hash = commands.add_parser(
        "skill-audit-hash",
        help="hash every file in a local skill directory for an audit record",
    )
    skill_audit_hash.add_argument("skill_dir", type=Path)

    skill_audit_keygen = commands.add_parser(
        "skill-audit-keygen",
        help="create an Ed25519 key pair for signed skill audit manifests",
    )
    skill_audit_keygen.add_argument("--private-key-out", type=Path, required=True)
    skill_audit_keygen.add_argument("--public-key-out", type=Path, required=True)

    skill_audit_sign = commands.add_parser(
        "skill-audit-sign",
        help="sign a current passing skill audit manifest with Ed25519",
    )
    skill_audit_sign.add_argument("manifest", type=Path)
    skill_audit_sign.add_argument("--skills-root", type=Path, required=True)
    skill_audit_sign.add_argument("--private-key", type=Path, required=True)
    skill_audit_sign.add_argument("--key-id", required=True)
    skill_audit_sign.add_argument("--source-repository", required=True)
    skill_audit_sign.add_argument("--source-commit", required=True)
    skill_audit_sign.add_argument("--json-out", type=Path, required=True)

    skill_audit_check = commands.add_parser(
        "skill-audit-check",
        help="check whether audit records match current local skill content",
    )
    skill_audit_check.add_argument("manifest", type=Path)
    skill_audit_check.add_argument("--skills-root", type=Path, required=True)
    skill_audit_check.add_argument(
        "--policy", type=Path, help="optional local allowlist and audit-age policy"
    )
    skill_audit_check.add_argument(
        "--signature", type=Path, help="optional detached Ed25519 manifest attestation"
    )
    skill_audit_check.add_argument("--expected-source-repository")
    skill_audit_check.add_argument("--expected-source-commit")
    skill_audit_check.add_argument("--json-out", type=Path)

    context_benchmark = commands.add_parser(
        "context-benchmark", help="measure tool-output size, evidence, and forbidden-text retention"
    )
    context_benchmark.add_argument("benchmark", type=Path)
    context_benchmark.add_argument("--json-out", type=Path)
    context_benchmark.add_argument("--html-out", type=Path)
    context_benchmark.add_argument(
        "--tokenizer",
        help="count output text with a local tiktoken encoding instead of the byte proxy",
    )
    context_benchmark.add_argument(
        "--bootstrap", type=int, default=2_000,
        help="paired case bootstrap draws for uncertainty intervals (minimum 100)",
    )
    context_benchmark.add_argument(
        "--seed", type=int, default=42, help="seed for paired case bootstrap sampling"
    )

    context_augment = commands.add_parser(
        "context-augment-log-dedupe",
        help="write a benchmark JSON with an added log-dedupe strategy (evidence-aware compression)",
    )
    context_augment.add_argument("benchmark", type=Path)
    context_augment.add_argument("out", type=Path)

    context_pr_evidence = commands.add_parser(
        "context-pr-evidence",
        help="emit a PR markdown block for context-benchmark gates (agent-strace validation pairing)",
    )
    context_pr_evidence.add_argument("benchmark", type=Path)
    context_pr_evidence.add_argument("--markdown-out", type=Path)
    context_pr_evidence.add_argument(
        "--tokenizer",
        help="count output text with a local tiktoken encoding instead of the byte proxy",
    )
    context_pr_evidence.add_argument(
        "--bootstrap", type=int, default=2_000,
        help="paired case bootstrap draws for uncertainty intervals (minimum 100)",
    )
    context_pr_evidence.add_argument(
        "--seed", type=int, default=42, help="seed for paired case bootstrap sampling"
    )

    review_benchmark = commands.add_parser(
        "review-benchmark",
        help="score structured code-review findings against local labelled source-diff fixtures",
    )
    review_benchmark.add_argument("benchmark", type=Path, help="labelled benchmark JSON")
    review_benchmark.add_argument("results", type=Path, help="structured reviewer runs JSON")
    review_benchmark.add_argument("--json-out", type=Path)
    review_benchmark.add_argument("--html-out", type=Path)

    review_trajectory = commands.add_parser(
        "review-trajectory",
        help="compare structured review scores across ordered source checkpoints",
    )
    review_trajectory.add_argument("manifest", type=Path, help="checkpoint trajectory JSON")
    review_trajectory.add_argument("--json-out", type=Path)
    review_trajectory.add_argument("--html-out", type=Path)

    review_import_ocr = commands.add_parser(
        "review-import-ocr",
        help="convert a complete Open Code Review JSON report to review-benchmark results",
    )
    review_import_ocr.add_argument("benchmark", type=Path, help="labelled benchmark JSON")
    review_import_ocr.add_argument("report", type=Path, help="Open Code Review JSON report")
    review_import_ocr.add_argument("--reviewer", required=True, help="reviewer and model label")
    review_import_ocr.add_argument("--run-id", required=True, help="stable ID for this run")
    review_import_ocr.add_argument("--out", type=Path, required=True, help="new results JSON path")

    context_relai_export = commands.add_parser(
        "context-relai-export",
        help="write a redacted trace-audit JSON for RELAI agent-eval-loop discover",
    )
    context_relai_export.add_argument("benchmark", type=Path)
    context_relai_export.add_argument("--json-out", type=Path, required=True)
    context_relai_export.add_argument(
        "--tokenizer",
        help="count output text with a local tiktoken encoding instead of the byte proxy",
    )
    context_relai_export.add_argument(
        "--bootstrap", type=int, default=2_000,
        help="paired case bootstrap draws for uncertainty intervals (minimum 100)",
    )
    context_relai_export.add_argument(
        "--seed", type=int, default=42, help="seed for paired case bootstrap sampling"
    )

    autofa_discover_import = commands.add_parser(
        "autofa-discover-import",
        help="convert portable failure-card JSON into RELAI discover audit shape",
    )
    autofa_discover_import.add_argument("export", type=Path)
    autofa_discover_import.add_argument("--json-out", type=Path, required=True)

    discover_ship_gate = commands.add_parser(
        "discover-ship-gate",
        help="grade RELAI discover audit for ship/hold/abstain_review (pairs ds-decision-agents)",
    )
    discover_ship_gate.add_argument("audit", type=Path, help="RELAI discover JSON from *-discover-import")
    discover_ship_gate.add_argument("--json-out", type=Path, help="optional ship receipt JSON")

    agent_crop_discover_import = commands.add_parser(
        "agent-crop-discover-import",
        help="convert local agent-crop JSONL friction into RELAI discover audit shape",
    )
    agent_crop_discover_import.add_argument("events", type=Path)
    agent_crop_discover_import.add_argument("--export-id", required=True)
    agent_crop_discover_import.add_argument("--json-out", type=Path, required=True)

    tinman_openclaw_import = commands.add_parser(
        "tinman-openclaw-discover-import",
        help="convert tinman-openclaw-eval JSON report into RELAI discover audit shape",
    )
    tinman_openclaw_import.add_argument("report", type=Path)
    tinman_openclaw_import.add_argument("--json-out", type=Path, required=True)

    general_case_import = commands.add_parser(
        "general-case-context-import",
        help="convert agent-evaluation-platform GeneralCase JSONL into context-benchmark JSON",
    )
    general_case_import.add_argument("dataset", type=Path)
    general_case_import.add_argument("--benchmark-id", required=True)
    general_case_import.add_argument("--json-out", type=Path, required=True)

    mcpmark_discover = commands.add_parser(
        "mcpmark-discover-import",
        help="convert portable MCPMark task summary JSON into RELAI discover audit shape",
    )
    mcpmark_discover.add_argument("report", type=Path)
    mcpmark_discover.add_argument("--json-out", type=Path, required=True)

    evalview_discover = commands.add_parser(
        "evalview-discover-import",
        help="convert portable EvalView golden-diff JSON into RELAI discover audit shape",
    )
    evalview_discover.add_argument("report", type=Path)
    evalview_discover.add_argument("--json-out", type=Path, required=True)

    agent_skills_eval_discover = commands.add_parser(
        "agent-skills-eval-discover-import",
        help="convert portable agent-skills-eval rubric summary JSON into RELAI discover audit",
    )
    agent_skills_eval_discover.add_argument("report", type=Path)
    agent_skills_eval_discover.add_argument("--json-out", type=Path, required=True)

    skillgrade_discover = commands.add_parser(
        "skillgrade-discover-import",
        help="convert portable Skillgrade task summary JSON into RELAI discover audit",
    )
    skillgrade_discover.add_argument("report", type=Path)
    skillgrade_discover.add_argument("--json-out", type=Path, required=True)

    harbor_run_discover = commands.add_parser(
        "harbor-run-discover-import",
        help="convert portable Harbor run summary JSON into RELAI discover audit",
    )
    harbor_run_discover.add_argument("report", type=Path)
    harbor_run_discover.add_argument("--json-out", type=Path, required=True)

    inspect_eval_discover = commands.add_parser(
        "inspect-eval-discover-import",
        help="convert portable Inspect AI eval run summary JSON into RELAI discover audit",
    )
    inspect_eval_discover.add_argument("report", type=Path)
    inspect_eval_discover.add_argument("--json-out", type=Path, required=True)

    langextract_discover = commands.add_parser(
        "langextract-discover-import",
        help="convert portable LangExtract chunk rollup JSON into RELAI discover audit",
    )
    langextract_discover.add_argument("report", type=Path)
    langextract_discover.add_argument("--json-out", type=Path, required=True)

    bloom_rollout_discover = commands.add_parser(
        "bloom-rollout-discover-import",
        help="convert portable Bloom behavioral rollout summary into RELAI discover audit",
    )
    bloom_rollout_discover.add_argument("report", type=Path)
    bloom_rollout_discover.add_argument("--json-out", type=Path, required=True)

    tau2_discover = commands.add_parser(
        "tau2-discover-import",
        help="convert portable tau2 simulation summary JSON into RELAI discover audit",
    )
    tau2_discover.add_argument("report", type=Path)
    tau2_discover.add_argument("--json-out", type=Path, required=True)

    claw_eval_discover = commands.add_parser(
        "claw-eval-discover-import",
        help="convert portable claw-eval Pass^3 summary JSON into RELAI discover audit",
    )
    claw_eval_discover.add_argument("report", type=Path)
    claw_eval_discover.add_argument("--json-out", type=Path, required=True)

    frontier_harness_discover = commands.add_parser(
        "frontier-harness-discover-import",
        help="convert portable FrontierHarness task summary JSON into RELAI discover audit",
    )
    frontier_harness_discover.add_argument("report", type=Path)
    frontier_harness_discover.add_argument("--json-out", type=Path, required=True)

    sanityharness_discover = commands.add_parser(
        "sanityharness-discover-import",
        help="convert portable SanityHarness eval summary JSON into RELAI discover audit",
    )
    sanityharness_discover.add_argument("report", type=Path)
    sanityharness_discover.add_argument("--json-out", type=Path, required=True)

    resolvelab_discover = commands.add_parser(
        "resolvelab-discover-import",
        help="convert portable ResolveLab episode grade summary into RELAI discover audit",
    )
    resolvelab_discover.add_argument("report", type=Path)
    resolvelab_discover.add_argument("--json-out", type=Path, required=True)

    tracely_discover = commands.add_parser(
        "tracely-discover-import",
        help="convert portable Tracely regression gate manifest into RELAI discover audit",
    )
    tracely_discover.add_argument("report", type=Path)
    tracely_discover.add_argument("--json-out", type=Path, required=True)

    tracerecheck_discover = commands.add_parser(
        "tracerecheck-discover-import",
        help="convert portable TraceRecheck recheck verdict JSON into RELAI discover audit",
    )
    tracerecheck_discover.add_argument("report", type=Path)
    tracerecheck_discover.add_argument("--json-out", type=Path, required=True)

    aec_discover = commands.add_parser(
        "aec-discover-import",
        help="convert portable Agent Eval Contract bundle JSON into RELAI discover audit",
    )
    aec_discover.add_argument("report", type=Path)
    aec_discover.add_argument("--json-out", type=Path, required=True)

    teb_discover = commands.add_parser(
        "teb-discover-import",
        help="convert portable Tool Eval Bench summary JSON into RELAI discover audit",
    )
    teb_discover.add_argument("report", type=Path)
    teb_discover.add_argument("--json-out", type=Path, required=True)

    waza_discover = commands.add_parser(
        "waza-discover-import",
        help="convert portable Microsoft Waza eval summary JSON into RELAI discover audit",
    )
    waza_discover.add_argument("report", type=Path)
    waza_discover.add_argument("--json-out", type=Path, required=True)

    kitaru_discover = commands.add_parser(
        "kitaru-discover-import",
        help="convert portable ZenML Kitaru eval summary JSON into RELAI discover audit",
    )
    kitaru_discover.add_argument("report", type=Path)
    kitaru_discover.add_argument("--json-out", type=Path, required=True)

    vercel_agent_eval_discover = commands.add_parser(
        "vercel-agent-eval-discover-import",
        help="convert portable @vercel/agent-eval experiment summary JSON into RELAI discover audit",
    )
    vercel_agent_eval_discover.add_argument("report", type=Path)
    vercel_agent_eval_discover.add_argument("--json-out", type=Path, required=True)

    parsebench_discover = commands.add_parser(
        "parsebench-discover-import",
        help="convert portable ParseBench 2 next-score dimension rollup JSON into RELAI discover audit",
    )
    parsebench_discover.add_argument("report", type=Path)
    parsebench_discover.add_argument("--json-out", type=Path, required=True)

    strands_eval_discover = commands.add_parser(
        "strands-eval-discover-import",
        help="convert portable Strands Evals experiment summary JSON into RELAI discover audit",
    )
    strands_eval_discover.add_argument("report", type=Path)
    strands_eval_discover.add_argument("--json-out", type=Path, required=True)

    roller_bench_discover = commands.add_parser(
        "roller-bench-discover-import",
        help="convert portable Roller bench_report/v1 rollup JSON into RELAI discover audit",
    )
    roller_bench_discover.add_argument("report", type=Path)
    roller_bench_discover.add_argument("--json-out", type=Path, required=True)

    assert_eval_discover = commands.add_parser(
        "assert-eval-discover-import",
        help="convert portable ASSERT assert.eval_report/v1 rollup JSON into RELAI discover audit",
    )
    assert_eval_discover.add_argument("report", type=Path)
    assert_eval_discover.add_argument("--json-out", type=Path, required=True)

    waku_gate_discover = commands.add_parser(
        "waku-gate-discover-import",
        help="convert portable Waku waku.release_gate/v1 rollup JSON into RELAI discover audit",
    )
    waku_gate_discover.add_argument("report", type=Path)
    waku_gate_discover.add_argument("--json-out", type=Path, required=True)

    hindsight_session_discover = commands.add_parser(
        "hindsight-session-discover-import",
        help=(
            "convert portable Hindsight hindsight.session_gate/v1 rollup JSON "
            "into RELAI discover audit"
        ),
    )
    hindsight_session_discover.add_argument("report", type=Path)
    hindsight_session_discover.add_argument("--json-out", type=Path, required=True)

    safelabs_eval_discover = commands.add_parser(
        "safelabs-eval-discover-import",
        help="convert portable SafeLabs safelabs.asi_report/v1 rollup JSON into RELAI discover audit",
    )
    safelabs_eval_discover.add_argument("report", type=Path)
    safelabs_eval_discover.add_argument("--json-out", type=Path, required=True)

    clawprobench_discover = commands.add_parser(
        "clawprobench-discover-import",
        help="convert portable ClawProBench clawpro.benchmark_report/v1 rollup JSON into RELAI discover audit",
    )
    clawprobench_discover.add_argument("report", type=Path)
    clawprobench_discover.add_argument("--json-out", type=Path, required=True)

    agentdojo_discover = commands.add_parser(
        "agentdojo-discover-import",
        help="convert portable AgentDojo agentdojo.suite_report/v1 rollup JSON into RELAI discover audit",
    )
    agentdojo_discover.add_argument("report", type=Path)
    agentdojo_discover.add_argument("--json-out", type=Path, required=True)

    pinchbench_discover = commands.add_parser(
        "pinchbench-discover-import",
        help="convert portable PinchBench pinchbench.run_report/v1 rollup JSON into RELAI discover audit",
    )
    pinchbench_discover.add_argument("report", type=Path)
    pinchbench_discover.add_argument("--json-out", type=Path, required=True)

    seclaw_discover = commands.add_parser(
        "seclaw-discover-import",
        help="convert portable SeClaw seclaw.bench_scores/v1 rollup JSON into RELAI discover audit",
    )
    seclaw_discover.add_argument("report", type=Path)
    seclaw_discover.add_argument("--json-out", type=Path, required=True)

    adr_detector_discover = commands.add_parser(
        "adr-detector-discover-import",
        help="convert portable Uber ADR adr.detector_report/v1 rollup JSON into RELAI discover audit",
    )
    adr_detector_discover.add_argument("report", type=Path)
    adr_detector_discover.add_argument("--json-out", type=Path, required=True)

    kevlar_discover = commands.add_parser(
        "kevlar-discover-import",
        help="convert portable Kevlar kevlar.aivss_report/v1 rollup JSON into RELAI discover audit",
    )
    kevlar_discover.add_argument("report", type=Path)
    kevlar_discover.add_argument("--json-out", type=Path, required=True)

    agent_eval_loop_discover = commands.add_parser(
        "agent-eval-loop-discover-import",
        help="convert portable RELAI agent-eval-loop compare rollup JSON into RELAI discover audit",
    )
    agent_eval_loop_discover.add_argument("report", type=Path)
    agent_eval_loop_discover.add_argument("--json-out", type=Path, required=True)

    adr_bench_run_discover = commands.add_parser(
        "adr-bench-run-discover-import",
        help="convert portable Uber ADR adr.bench_run_report/v1 execution rollup JSON into RELAI discover audit",
    )
    adr_bench_run_discover.add_argument("report", type=Path)
    adr_bench_run_discover.add_argument("--json-out", type=Path, required=True)

    aicgseceval_discover = commands.add_parser(
        "aicgseceval-discover-import",
        help="convert portable Tencent AICGSecEval aicgseceval.scan_report/v1 scan rollup JSON into RELAI discover audit",
    )
    aicgseceval_discover.add_argument("report", type=Path)
    aicgseceval_discover.add_argument("--json-out", type=Path, required=True)

    cyberplayground_discover = commands.add_parser(
        "cyberplayground-discover-import",
        help="convert portable CyberPlayground cyberplayground.grade_report/v1 memory grade rollup JSON into RELAI discover audit",
    )
    cyberplayground_discover.add_argument("report", type=Path)
    cyberplayground_discover.add_argument("--json-out", type=Path, required=True)

    cyberplayground_web_discover = commands.add_parser(
        "cyberplayground-web-discover-import",
        help="convert portable CyberPlayground cyberplayground.web_audit_report/v1 web judge rollup JSON into RELAI discover audit",
    )
    cyberplayground_web_discover.add_argument("report", type=Path)
    cyberplayground_web_discover.add_argument("--json-out", type=Path, required=True)

    skillsbench_discover = commands.add_parser(
        "skillsbench-discover-import",
        help="convert portable SkillsBench skillsbench.eval_rollup/v1 eval rollup JSON into RELAI discover audit",
    )
    skillsbench_discover.add_argument("report", type=Path)
    skillsbench_discover.add_argument("--json-out", type=Path, required=True)

    futureagi_discover = commands.add_parser(
        "futureagi-discover-import",
        help="convert portable Future AGI futureagi.sim_rollup/v1 scenario JSON into RELAI discover audit",
    )
    futureagi_discover.add_argument("report", type=Path)
    futureagi_discover.add_argument("--json-out", type=Path, required=True)

    nemogym_discover = commands.add_parser(
        "nemogym-discover-import",
        help="convert portable NeMo Gym nemogym.eval_rollup/v1 eval rollup JSON into RELAI discover audit",
    )
    nemogym_discover.add_argument("report", type=Path)
    nemogym_discover.add_argument("--json-out", type=Path, required=True)

    agentenv_discover = commands.add_parser(
        "agentenv-discover-import",
        help="convert portable AgentEnv agentenv.task_eval_rollup/v1 task eval JSON into RELAI discover audit",
    )
    agentenv_discover.add_argument("report", type=Path)
    agentenv_discover.add_argument("--json-out", type=Path, required=True)

    clawbench_discover = commands.add_parser(
        "clawbench-discover-import",
        help="convert portable ClawBench clawbench.task_eval_rollup/v1 task eval JSON into RELAI discover audit",
    )
    clawbench_discover.add_argument("report", type=Path)
    clawbench_discover.add_argument("--json-out", type=Path, required=True)

    pandaprobe_discover = commands.add_parser(
        "pandaprobe-discover-import",
        help="convert portable PandaProbe pandaprobe.eval_run_rollup/v1 eval JSON into RELAI discover audit",
    )
    pandaprobe_discover.add_argument("report", type=Path)
    pandaprobe_discover.add_argument("--json-out", type=Path, required=True)

    traceroot_discover = commands.add_parser(
        "traceroot-discover-import",
        help="convert portable TraceRoot traceroot.eval_run_rollup/v1 eval JSON into RELAI discover audit",
    )
    traceroot_discover.add_argument("report", type=Path)
    traceroot_discover.add_argument("--json-out", type=Path, required=True)

    agentstrace_discover = commands.add_parser(
        "agentstrace-discover-import",
        help="convert portable agent-strace agentstrace.session_review_rollup/v1 JSON into RELAI discover audit",
    )
    agentstrace_discover.add_argument("report", type=Path)
    agentstrace_discover.add_argument("--json-out", type=Path, required=True)
    agentrail_discover = commands.add_parser(
        "agentrail-discover-import",
        help="convert portable Agentrail agentrail.readiness_rollup/v1 JSON into RELAI discover audit",
    )
    agentrail_discover.add_argument("report", type=Path)
    agentrail_discover.add_argument("--json-out", type=Path, required=True)
    noca_discover = commands.add_parser(
        "noca-discover-import",
        help="convert portable NVIDIA NOCA noca.task_eval_rollup/v1 JSON into RELAI discover audit",
    )
    noca_discover.add_argument("report", type=Path)
    noca_discover.add_argument("--json-out", type=Path, required=True)
    sandbox_conformance_discover = commands.add_parser(
        "sandbox-conformance-discover-import",
        help="convert published sandbox-conformance per-runtime JSON results into a RELAI audit",
    )
    sandbox_conformance_discover.add_argument("report", type=Path)
    sandbox_conformance_discover.add_argument("--json-out", type=Path, required=True)
    sandbox_conformance_compare = commands.add_parser(
        "sandbox-conformance-compare",
        help="compare two sandbox-conformance results and fail on candidate gaps or regressions",
    )
    sandbox_conformance_compare.add_argument("--baseline", type=Path, required=True)
    sandbox_conformance_compare.add_argument("--candidate", type=Path, required=True)
    sandbox_conformance_compare.add_argument("--json-out", type=Path, required=True)
    harness2_discover = commands.add_parser(
        "harness2-discover-import",
        help="convert portable Harness² harness2.refinement_rollup/v1 JSON into RELAI discover audit",
    )
    harness2_discover.add_argument("report", type=Path)
    harness2_discover.add_argument("--json-out", type=Path, required=True)
    shannon_discover = commands.add_parser(
        "shannon-discover-import",
        help="convert portable Shannon shannon.scan_receipt/v1 JSON into RELAI discover audit",
    )
    shannon_discover.add_argument("report", type=Path)
    shannon_discover.add_argument("--json-out", type=Path, required=True)
    websitebench_discover = commands.add_parser(
        "websitebench-discover-import",
        help="convert portable WebsiteBench websitebench.rebuild_rollup/v1 JSON into RELAI discover audit",
    )
    websitebench_discover.add_argument("report", type=Path)
    websitebench_discover.add_argument("--json-out", type=Path, required=True)
    ifixai_discover = commands.add_parser(
        "ifixai-discover-import",
        help="convert portable iFixAi ifixai.scorecard_rollup/v1 JSON into RELAI discover audit",
    )
    ifixai_discover.add_argument("report", type=Path)
    ifixai_discover.add_argument("--json-out", type=Path, required=True)
    mlebench_discover = commands.add_parser(
        "mlebench-discover-import",
        help="convert portable MLE-bench mlebench.medal_rollup/v1 JSON into RELAI discover audit",
    )
    mlebench_discover.add_argument("report", type=Path)
    mlebench_discover.add_argument("--json-out", type=Path, required=True)
    verifiers_discover = commands.add_parser(
        "verifiers-discover-import",
        help="convert portable Prime Verifiers verifiers.rollout_rollup/v1 JSON into RELAI discover audit",
    )
    verifiers_discover.add_argument("report", type=Path)
    verifiers_discover.add_argument("--json-out", type=Path, required=True)
    giskard_discover = commands.add_parser(
        "giskard-discover-import",
        help="convert portable Giskard v3 checks suite rollup JSON into RELAI discover audit",
    )
    giskard_discover.add_argument("report", type=Path)
    giskard_discover.add_argument("--json-out", type=Path, required=True)
    agent_learning_report = commands.add_parser(
        "agent-learning-report-import",
        help="audit a native Agent Learning Kit simulation-report JSON file",
    )
    agent_learning_report.add_argument("report", type=Path)
    agent_learning_report.add_argument("--json-out", type=Path, required=True)
    agent_learning_run = commands.add_parser(
        "agent-learning-run-import",
        help="audit an Agent Learning Kit run.v1 JSON artifact without copying run content",
    )
    agent_learning_run.add_argument("report", type=Path)
    agent_learning_run.add_argument("--json-out", type=Path, required=True)
    agent_learning_run.add_argument(
        "--require-pass",
        action="store_true",
        help="exit 1 unless run status and aggregate counts show a consistent pass",
    )
    futureagi_trace_seed = commands.add_parser(
        "futureagi-trace-seed",
        help="create private-by-default, human-reviewable cases from Future AGI trace JSONL",
    )
    futureagi_trace_seed.add_argument("traces", type=Path)
    futureagi_trace_seed.add_argument("--json-out", type=Path, required=True)
    futureagi_trace_seed.add_argument(
        "--include-content",
        action="store_true",
        help="include raw inputs and candidate outputs, which may contain private data",
    )
    langfuse_discover = commands.add_parser(
        "langfuse-discover-import",
        help="convert portable Langfuse trace score rollup JSON into RELAI discover audit",
    )
    langfuse_discover.add_argument("report", type=Path)
    langfuse_discover.add_argument("--json-out", type=Path, required=True)
    opik_discover = commands.add_parser(
        "opik-discover-import",
        help="convert portable Opik experiment metric rollup JSON into RELAI discover audit",
    )
    opik_discover.add_argument("report", type=Path)
    opik_discover.add_argument("--json-out", type=Path, required=True)
    langwatch_discover = commands.add_parser(
        "langwatch-discover-import",
        help="convert portable LangWatch scenario suite rollup JSON into RELAI discover audit",
    )
    langwatch_discover.add_argument("report", type=Path)
    langwatch_discover.add_argument("--json-out", type=Path, required=True)

    phoenix_discover = commands.add_parser(
        "phoenix-discover-import",
        help="convert portable Phoenix playground evaluator rollup JSON into RELAI discover audit",
    )
    phoenix_discover.add_argument("report", type=Path)
    phoenix_discover.add_argument("--json-out", type=Path, required=True)

    deepeval_discover = commands.add_parser(
        "deepeval-discover-import",
        help="convert portable DeepEval golden test rollup JSON into RELAI discover audit",
    )
    deepeval_discover.add_argument("report", type=Path)
    deepeval_discover.add_argument("--json-out", type=Path, required=True)

    trulens_discover = commands.add_parser(
        "trulens-discover-import",
        help="convert portable TruLens feedback run rollup JSON into RELAI discover audit",
    )
    trulens_discover.add_argument("report", type=Path)
    trulens_discover.add_argument("--json-out", type=Path, required=True)

    openlit_discover = commands.add_parser(
        "openlit-discover-import",
        help="convert portable OpenLit guardrail span rollup JSON into RELAI discover audit",
    )
    openlit_discover.add_argument("report", type=Path)
    openlit_discover.add_argument("--json-out", type=Path, required=True)

    mlflow_discover = commands.add_parser(
        "mlflow-discover-import",
        help="convert portable MLflow GenAI scorer rollup JSON into RELAI discover audit",
    )
    mlflow_discover.add_argument("report", type=Path)
    mlflow_discover.add_argument("--json-out", type=Path, required=True)

    mlflow_assessment_seed = commands.add_parser(
        "mlflow-assessment-seed",
        help="create human-reviewable regression seeds from saved MLflow assessments",
    )
    mlflow_assessment_seed.add_argument("traces", type=Path)
    mlflow_assessment_seed.add_argument("--json-out", type=Path, required=True)
    mlflow_assessment_seed.add_argument(
        "--include-source-traces",
        action="store_true",
        help="include complete source spans in the output (may contain private data)",
    )

    mlflow_eval_result = commands.add_parser(
        "mlflow-evaluation-import",
        help="audit row-level feedback from a saved MLflow GenAI evaluation result",
    )
    mlflow_eval_result.add_argument("result", type=Path)
    mlflow_eval_result.add_argument("--json-out", type=Path, required=True)
    mlflow_eval_result.add_argument(
        "--include-values",
        action="store_true",
        help="include raw scorer values, which may contain private text",
    )

    mlflow_issue_diff = commands.add_parser(
        "mlflow-issue-diff",
        help="compare two local MLflow GenAI issue snapshots",
    )
    mlflow_issue_diff.add_argument("baseline", type=Path)
    mlflow_issue_diff.add_argument("candidate", type=Path)
    mlflow_issue_diff.add_argument("--json-out", type=Path, required=True)
    mlflow_issue_diff.add_argument(
        "--include-text",
        action="store_true",
        help="include changed issue names and narrative text in the report",
    )

    laminar_discover = commands.add_parser(
        "laminar-discover-import",
        help="convert portable Laminar eval suite rollup JSON into RELAI discover audit",
    )
    laminar_discover.add_argument("report", type=Path)
    laminar_discover.add_argument("--json-out", type=Path, required=True)

    helicone_discover = commands.add_parser(
        "helicone-discover-import",
        help="convert portable Helicone gateway property rollup JSON into RELAI discover audit",
    )
    helicone_discover.add_argument("report", type=Path)
    helicone_discover.add_argument("--json-out", type=Path, required=True)

    autoevals_discover = commands.add_parser(
        "autoevals-discover-import",
        help="convert portable AutoEvals grader rollup JSON into RELAI discover audit",
    )
    autoevals_discover.add_argument("report", type=Path)
    autoevals_discover.add_argument("--json-out", type=Path, required=True)

    langsmith_discover = commands.add_parser(
        "langsmith-discover-import",
        help="convert portable LangSmith dataset evaluator rollup JSON into RELAI discover audit",
    )
    langsmith_discover.add_argument("report", type=Path)
    langsmith_discover.add_argument("--json-out", type=Path, required=True)

    ragas_discover = commands.add_parser(
        "ragas-discover-import",
        help="convert portable Ragas sample metric rollup JSON into RELAI discover audit",
    )
    ragas_discover.add_argument("report", type=Path)
    ragas_discover.add_argument("--json-out", type=Path, required=True)

    promptfoo_discover = commands.add_parser(
        "promptfoo-discover-import",
        help="convert portable Promptfoo assertion rollup JSON into RELAI discover audit",
    )
    promptfoo_discover.add_argument("report", type=Path)
    promptfoo_discover.add_argument("--json-out", type=Path, required=True)

    jina_reader_discover = commands.add_parser(
        "jina-reader-discover-import",
        help="convert portable Jina Reader fetch-chunk rollup JSON into RELAI discover audit",
    )
    jina_reader_discover.add_argument("report", type=Path)
    jina_reader_discover.add_argument("--json-out", type=Path, required=True)

    scrapegraph_discover = commands.add_parser(
        "scrapegraph-discover-import",
        help="convert portable ScrapeGraphAI graph-node rollup JSON into RELAI discover audit",
    )
    scrapegraph_discover.add_argument("report", type=Path)
    scrapegraph_discover.add_argument("--json-out", type=Path, required=True)

    stagehand_discover = commands.add_parser(
        "stagehand-discover-import",
        help="convert portable Stagehand browser-action rollup JSON into RELAI discover audit",
    )
    stagehand_discover.add_argument("report", type=Path)
    stagehand_discover.add_argument("--json-out", type=Path, required=True)

    judgeval_discover = commands.add_parser(
        "judgeval-discover-import",
        help="convert portable Judgeval judge label rollup JSON into RELAI discover audit",
    )
    judgeval_discover.add_argument("report", type=Path)
    judgeval_discover.add_argument("--json-out", type=Path, required=True)

    openllmetry_discover = commands.add_parser(
        "openllmetry-discover-import",
        help="convert portable OpenLLMetry GenAI eval span rollup JSON into RELAI discover audit",
    )
    openllmetry_discover.add_argument("report", type=Path)
    openllmetry_discover.add_argument("--json-out", type=Path, required=True)

    weave_discover = commands.add_parser(
        "weave-discover-import",
        help="convert portable Weave scorer rollup JSON into RELAI discover audit",
    )
    weave_discover.add_argument("report", type=Path)
    weave_discover.add_argument("--json-out", type=Path, required=True)

    litellm_discover = commands.add_parser(
        "litellm-discover-import",
        help="convert portable LiteLLM router deployment rollup JSON into RELAI discover audit",
    )
    litellm_discover.add_argument("report", type=Path)
    litellm_discover.add_argument("--json-out", type=Path, required=True)

    garak_discover = commands.add_parser(
        "garak-discover-import",
        help="convert portable Garak probe rollup JSON into RELAI discover audit",
    )
    garak_discover.add_argument("report", type=Path)
    garak_discover.add_argument("--json-out", type=Path, required=True)

    portkey_discover = commands.add_parser(
        "portkey-discover-import",
        help="convert portable Portkey guardrail policy rollup JSON into RELAI discover audit",
    )
    portkey_discover.add_argument("report", type=Path)
    portkey_discover.add_argument("--json-out", type=Path, required=True)

    agenta_discover = commands.add_parser(
        "agenta-discover-import",
        help="convert portable Agenta variant evaluator rollup JSON into RELAI discover audit",
    )
    agenta_discover.add_argument("report", type=Path)
    agenta_discover.add_argument("--json-out", type=Path, required=True)

    evidently_discover = commands.add_parser(
        "evidently-discover-import",
        help="convert portable Evidently LLM descriptor rollup JSON into RELAI discover audit",
    )
    evidently_discover.add_argument("report", type=Path)
    evidently_discover.add_argument("--json-out", type=Path, required=True)

    openai_evals_discover = commands.add_parser(
        "openai-evals-discover-import",
        help="convert portable OpenAI Evals registry task rollup JSON into RELAI discover audit",
    )
    openai_evals_discover.add_argument("report", type=Path)
    openai_evals_discover.add_argument("--json-out", type=Path, required=True)

    lm_eval_harness_discover = commands.add_parser(
        "lm-eval-harness-discover-import",
        help="convert portable lm-evaluation-harness task rollup JSON into RELAI discover audit",
    )
    lm_eval_harness_discover.add_argument("report", type=Path)
    lm_eval_harness_discover.add_argument("--json-out", type=Path, required=True)

    evalscope_discover = commands.add_parser(
        "evalscope-discover-import",
        help="convert portable EvalScope benchmark task rollup JSON into RELAI discover audit",
    )
    evalscope_discover.add_argument("report", type=Path)
    evalscope_discover.add_argument("--json-out", type=Path, required=True)

    routellm_discover = commands.add_parser(
        "routellm-discover-import",
        help="convert portable RouteLLM route eval rollup JSON into RELAI discover audit",
    )
    routellm_discover.add_argument("report", type=Path)
    routellm_discover.add_argument("--json-out", type=Path, required=True)

    ragaai_catalyst_discover = commands.add_parser(
        "ragaai-catalyst-discover-import",
        help="convert portable RagaAI Catalyst experiment metric rollup JSON into RELAI discover audit",
    )
    ragaai_catalyst_discover.add_argument("report", type=Path)
    ragaai_catalyst_discover.add_argument("--json-out", type=Path, required=True)

    agno_discover = commands.add_parser(
        "agno-discover-import",
        help="convert portable Agno session eval rollup JSON into RELAI discover audit",
    )
    agno_discover.add_argument("report", type=Path)
    agno_discover.add_argument("--json-out", type=Path, required=True)

    pydantic_ai_discover = commands.add_parser(
        "pydantic-ai-discover-import",
        help="convert portable Pydantic AI tool validation rollup JSON into RELAI discover audit",
    )
    pydantic_ai_discover.add_argument("report", type=Path)
    pydantic_ai_discover.add_argument("--json-out", type=Path, required=True)

    smolagents_discover = commands.add_parser(
        "smolagents-discover-import",
        help="convert portable smolagents code-step rollup JSON into RELAI discover audit",
    )
    smolagents_discover.add_argument("report", type=Path)
    smolagents_discover.add_argument("--json-out", type=Path, required=True)

    browser_use_discover = commands.add_parser(
        "browser-use-discover-import",
        help="convert portable browser-use navigation-step rollup JSON into RELAI discover audit",
    )
    browser_use_discover.add_argument("report", type=Path)
    browser_use_discover.add_argument("--json-out", type=Path, required=True)

    browserbase_discover = commands.add_parser(
        "browserbase-discover-import",
        help="convert portable Browserbase session rollup JSON into RELAI discover audit",
    )
    browserbase_discover.add_argument("report", type=Path)
    browserbase_discover.add_argument("--json-out", type=Path, required=True)

    crewai_discover = commands.add_parser(
        "crewai-discover-import",
        help="convert portable crewAI crew-task rollup JSON into RELAI discover audit",
    )
    crewai_discover.add_argument("report", type=Path)
    crewai_discover.add_argument("--json-out", type=Path, required=True)

    langchain_discover = commands.add_parser(
        "langchain-discover-import",
        help="convert portable LangChain LCEL runnable-step rollup JSON into RELAI discover audit",
    )
    langchain_discover.add_argument("report", type=Path)
    langchain_discover.add_argument("--json-out", type=Path, required=True)

    langgraph_discover = commands.add_parser(
        "langgraph-discover-import",
        help="convert portable LangGraph graph-node rollup JSON into RELAI discover audit",
    )
    langgraph_discover.add_argument("report", type=Path)
    langgraph_discover.add_argument("--json-out", type=Path, required=True)

    autogen_discover = commands.add_parser(
        "autogen-discover-import",
        help="convert portable AutoGen agent-chat rollup JSON into RELAI discover audit",
    )
    autogen_discover.add_argument("report", type=Path)
    autogen_discover.add_argument("--json-out", type=Path, required=True)

    llama_index_discover = commands.add_parser(
        "llama-index-discover-import",
        help="convert portable LlamaIndex workflow-step rollup JSON into RELAI discover audit",
    )
    llama_index_discover.add_argument("report", type=Path)
    llama_index_discover.add_argument("--json-out", type=Path, required=True)

    llamaparse_discover = commands.add_parser(
        "llamaparse-discover-import",
        help="convert portable LlamaParse document page rollup JSON into RELAI discover audit",
    )
    llamaparse_discover.add_argument("report", type=Path)
    llamaparse_discover.add_argument("--json-out", type=Path, required=True)

    pathway_discover = commands.add_parser(
        "pathway-discover-import",
        help="convert portable Pathway streaming pipeline rollup JSON into RELAI discover audit",
    )
    pathway_discover.add_argument("report", type=Path)
    pathway_discover.add_argument("--json-out", type=Path, required=True)

    docling_discover = commands.add_parser(
        "docling-discover-import",
        help="convert portable Docling conversion-stage rollup JSON into RELAI discover audit",
    )
    docling_discover.add_argument("report", type=Path)
    docling_discover.add_argument("--json-out", type=Path, required=True)

    mineru_discover = commands.add_parser(
        "mineru-discover-import",
        help="convert portable MinerU content-block extraction rollup JSON into RELAI discover audit",
    )
    mineru_discover.add_argument("report", type=Path)
    mineru_discover.add_argument("--json-out", type=Path, required=True)

    marker_discover = commands.add_parser(
        "marker-discover-import",
        help="convert portable Marker per-page assembly rollup JSON into RELAI discover audit",
    )
    marker_discover.add_argument("report", type=Path)
    marker_discover.add_argument("--json-out", type=Path, required=True)

    surya_discover = commands.add_parser(
        "surya-discover-import",
        help="convert portable Surya per-region layout detection rollup JSON into RELAI discover audit",
    )
    surya_discover.add_argument("report", type=Path)
    surya_discover.add_argument("--json-out", type=Path, required=True)

    skyvern_discover = commands.add_parser(
        "skyvern-discover-import",
        help="convert portable Skyvern workflow rollup JSON into RELAI discover audit",
    )
    skyvern_discover.add_argument("report", type=Path)
    skyvern_discover.add_argument("--json-out", type=Path, required=True)

    olmocr_discover = commands.add_parser(
        "olmocr-discover-import",
        help="convert portable olmOCR per-page VLM transcript rollup JSON into RELAI discover audit",
    )
    olmocr_discover.add_argument("report", type=Path)
    olmocr_discover.add_argument("--json-out", type=Path, required=True)

    paddleocr_discover = commands.add_parser(
        "paddleocr-discover-import",
        help="convert portable PaddleOCR per-text-line det+rec rollup JSON into RELAI discover audit",
    )
    paddleocr_discover.add_argument("report", type=Path)
    paddleocr_discover.add_argument("--json-out", type=Path, required=True)

    nougat_discover = commands.add_parser(
        "nougat-discover-import",
        help="convert portable Nougat per-academic-block-kind rollup JSON into RELAI discover audit",
    )
    nougat_discover.add_argument("report", type=Path)
    nougat_discover.add_argument("--json-out", type=Path, required=True)

    deepseek_ocr_discover = commands.add_parser(
        "deepseek-ocr-discover-import",
        help="convert portable DeepSeek-OCR per-document-tile VLM read rollup JSON into RELAI discover audit",
    )
    deepseek_ocr_discover.add_argument("report", type=Path)
    deepseek_ocr_discover.add_argument("--json-out", type=Path, required=True)

    fastmcp_discover = commands.add_parser(
        "fastmcp-discover-import",
        help="convert portable FastMCP per-registered-tool exercise rollup JSON into RELAI discover audit",
    )
    fastmcp_discover.add_argument("report", type=Path)
    fastmcp_discover.add_argument("--json-out", type=Path, required=True)

    openhands_discover = commands.add_parser(
        "openhands-discover-import",
        help="convert portable OpenHands per-agent-iteration sandbox rollup JSON into RELAI discover audit",
    )
    openhands_discover.add_argument("report", type=Path)
    openhands_discover.add_argument("--json-out", type=Path, required=True)

    camel_discover = commands.add_parser(
        "camel-discover-import",
        help="convert portable CAMEL per-society-role rollup JSON into RELAI discover audit",
    )
    camel_discover.add_argument("report", type=Path)
    camel_discover.add_argument("--json-out", type=Path, required=True)

    a2a_discover = commands.add_parser(
        "a2a-discover-import",
        help="convert portable A2A per-message-kind exchange rollup JSON into RELAI discover audit",
    )
    a2a_discover.add_argument("report", type=Path)
    a2a_discover.add_argument("--json-out", type=Path, required=True)

    adk_discover = commands.add_parser(
        "adk-discover-import",
        help="convert portable Google ADK per-session tool call rollup JSON into RELAI discover audit",
    )
    adk_discover.add_argument("report", type=Path)
    adk_discover.add_argument("--json-out", type=Path, required=True)

    mastra_discover = commands.add_parser(
        "mastra-discover-import",
        help="convert portable Mastra workflow-step rollup JSON into RELAI discover audit",
    )
    mastra_discover.add_argument("report", type=Path)
    mastra_discover.add_argument("--json-out", type=Path, required=True)

    rag_anything_discover = commands.add_parser(
        "rag-anything-discover-import",
        help="convert portable RAG-Anything modality-bundle rollup JSON into RELAI discover audit",
    )
    rag_anything_discover.add_argument("report", type=Path)
    rag_anything_discover.add_argument("--json-out", type=Path, required=True)

    dspy_discover = commands.add_parser(
        "dspy-discover-import",
        help="convert portable DSPy program-module rollup JSON into RELAI discover audit",
    )
    dspy_discover.add_argument("report", type=Path)
    dspy_discover.add_argument("--json-out", type=Path, required=True)

    instructor_discover = commands.add_parser(
        "instructor-discover-import",
        help="convert portable Instructor response-field validation rollup JSON into RELAI discover audit",
    )
    instructor_discover.add_argument("report", type=Path)
    instructor_discover.add_argument("--json-out", type=Path, required=True)

    semantic_kernel_discover = commands.add_parser(
        "semantic-kernel-discover-import",
        help="convert portable Semantic Kernel plugin-function invoke rollup JSON into RELAI discover audit",
    )
    semantic_kernel_discover.add_argument("report", type=Path)
    semantic_kernel_discover.add_argument("--json-out", type=Path, required=True)

    mirascope_discover = commands.add_parser(
        "mirascope-discover-import",
        help="convert portable Mirascope decorated-call rollup JSON into RELAI discover audit",
    )
    mirascope_discover.add_argument("report", type=Path)
    mirascope_discover.add_argument("--json-out", type=Path, required=True)

    outlines_discover = commands.add_parser(
        "outlines-discover-import",
        help="convert portable Outlines generation-guide rollup JSON into RELAI discover audit",
    )
    outlines_discover.add_argument("report", type=Path)
    outlines_discover.add_argument("--json-out", type=Path, required=True)

    guardrails_discover = commands.add_parser(
        "guardrails-discover-import",
        help="convert portable Guardrails validator rollup JSON into RELAI discover audit",
    )
    guardrails_discover.add_argument("report", type=Path)
    guardrails_discover.add_argument("--json-out", type=Path, required=True)

    baml_discover = commands.add_parser(
        "baml-discover-import",
        help="convert portable BAML function rollup JSON into RELAI discover audit",
    )
    baml_discover.add_argument("report", type=Path)
    baml_discover.add_argument("--json-out", type=Path, required=True)

    baserun_discover = commands.add_parser(
        "baserun-discover-import",
        help="convert portable Baserun per-experiment eval rollup JSON into RELAI discover audit",
    )
    baserun_discover.add_argument("report", type=Path)
    baserun_discover.add_argument("--json-out", type=Path, required=True)

    beeai_discover = commands.add_parser(
        "beeai-discover-import",
        help="convert portable Bee Agent Framework agent-role rollup JSON into RELAI discover audit",
    )
    beeai_discover.add_argument("report", type=Path)
    beeai_discover.add_argument("--json-out", type=Path, required=True)

    agentscope_discover = commands.add_parser(
        "agentscope-discover-import",
        help="convert portable AgentScope pipeline stage rollup JSON into RELAI discover audit",
    )
    agentscope_discover.add_argument("report", type=Path)
    agentscope_discover.add_argument("--json-out", type=Path, required=True)

    atomic_agents_discover = commands.add_parser(
        "atomic-agents-discover-import",
        help="convert portable Atomic Agents capability slot rollup JSON into RELAI discover audit",
    )
    atomic_agents_discover.add_argument("report", type=Path)
    atomic_agents_discover.add_argument("--json-out", type=Path, required=True)

    swarms_discover = commands.add_parser(
        "swarms-discover-import",
        help="convert portable Swarms swarm member rollup JSON into RELAI discover audit",
    )
    swarms_discover.add_argument("report", type=Path)
    swarms_discover.add_argument("--json-out", type=Path, required=True)

    controlflow_discover = commands.add_parser(
        "controlflow-discover-import",
        help="convert portable ControlFlow flow-task rollup JSON into RELAI discover audit",
    )
    controlflow_discover.add_argument("report", type=Path)
    controlflow_discover.add_argument("--json-out", type=Path, required=True)

    agent_framework_discover = commands.add_parser(
        "agent-framework-discover-import",
        help="convert portable Microsoft Agent Framework plugin rollup JSON into RELAI discover audit",
    )
    agent_framework_discover.add_argument("report", type=Path)
    agent_framework_discover.add_argument("--json-out", type=Path, required=True)

    composio_discover = commands.add_parser(
        "composio-discover-import",
        help="convert portable Composio connected-app action rollup JSON into RELAI discover audit",
    )
    composio_discover.add_argument("report", type=Path)
    composio_discover.add_argument("--json-out", type=Path, required=True)

    e2b_discover = commands.add_parser(
        "e2b-discover-import",
        help="convert portable E2B sandbox resource rollup JSON into RELAI discover audit",
    )
    e2b_discover.add_argument("report", type=Path)
    e2b_discover.add_argument("--json-out", type=Path, required=True)

    daytona_discover = commands.add_parser(
        "daytona-discover-import",
        help="convert portable Daytona workspace service rollup JSON into RELAI discover audit",
    )
    daytona_discover.add_argument("report", type=Path)
    daytona_discover.add_argument("--json-out", type=Path, required=True)

    modal_discover = commands.add_parser(
        "modal-discover-import",
        help="convert portable Modal function invocation rollup JSON into RELAI discover audit",
    )
    modal_discover.add_argument("report", type=Path)
    modal_discover.add_argument("--json-out", type=Path, required=True)

    agentops_discover = commands.add_parser(
        "agentops-discover-import",
        help="convert portable AgentOps session monitoring rollup JSON into RELAI discover audit",
    )
    agentops_discover.add_argument("report", type=Path)
    agentops_discover.add_argument("--json-out", type=Path, required=True)

    runpod_discover = commands.add_parser(
        "runpod-discover-import",
        help="convert portable RunPod per-pod GPU rollup JSON into RELAI discover audit",
    )
    runpod_discover.add_argument("report", type=Path)
    runpod_discover.add_argument("--json-out", type=Path, required=True)

    northflank_discover = commands.add_parser(
        "northflank-discover-import",
        help="convert portable Northflank per-service deployment rollup JSON into RELAI discover audit",
    )
    northflank_discover.add_argument("report", type=Path)
    northflank_discover.add_argument("--json-out", type=Path, required=True)

    blaxel_discover = commands.add_parser(
        "blaxel-discover-import",
        help="convert portable Blaxel per-sandbox isolation rollup JSON into RELAI discover audit",
    )
    blaxel_discover.add_argument("report", type=Path)
    blaxel_discover.add_argument("--json-out", type=Path, required=True)

    marvin_discover = commands.add_parser(
        "marvin-discover-import",
        help="convert portable Marvin task rollup JSON into RELAI discover audit",
    )
    marvin_discover.add_argument("report", type=Path)
    marvin_discover.add_argument("--json-out", type=Path, required=True)

    sglang_discover = commands.add_parser(
        "sglang-discover-import",
        help="convert portable SGLang serving batch rollup JSON into RELAI discover audit",
    )
    sglang_discover.add_argument("report", type=Path)
    sglang_discover.add_argument("--json-out", type=Path, required=True)

    vllm_discover = commands.add_parser(
        "vllm-discover-import",
        help="convert portable vLLM scheduler slot rollup JSON into RELAI discover audit",
    )
    vllm_discover.add_argument("report", type=Path)
    vllm_discover.add_argument("--json-out", type=Path, required=True)

    llama_cpp_discover = commands.add_parser(
        "llama-cpp-discover-import",
        help="convert portable llama.cpp inference slot rollup JSON into RELAI discover audit",
    )
    llama_cpp_discover.add_argument("report", type=Path)
    llama_cpp_discover.add_argument("--json-out", type=Path, required=True)

    ollama_discover = commands.add_parser(
        "ollama-discover-import",
        help="convert portable Ollama model-layer pull rollup JSON into RELAI discover audit",
    )
    ollama_discover.add_argument("report", type=Path)
    ollama_discover.add_argument("--json-out", type=Path, required=True)

    lmdeploy_discover = commands.add_parser(
        "lmdeploy-discover-import",
        help="convert portable LMDeploy inference pipeline rollup JSON into RELAI discover audit",
    )
    lmdeploy_discover.add_argument("report", type=Path)
    lmdeploy_discover.add_argument("--json-out", type=Path, required=True)

    haystack_discover = commands.add_parser(
        "haystack-discover-import",
        help="convert portable Haystack RAG pipeline rollup JSON into RELAI discover audit",
    )
    haystack_discover.add_argument("report", type=Path)
    haystack_discover.add_argument("--json-out", type=Path, required=True)

    tensorrt_llm_discover = commands.add_parser(
        "tensorrt-llm-discover-import",
        help="convert portable TensorRT-LLM engine build rollup JSON into RELAI discover audit",
    )
    tensorrt_llm_discover.add_argument("report", type=Path)
    tensorrt_llm_discover.add_argument("--json-out", type=Path, required=True)

    deepspeed_discover = commands.add_parser(
        "deepspeed-discover-import",
        help="convert portable DeepSpeed ZeRO shard rollup JSON into RELAI discover audit",
    )
    deepspeed_discover.add_argument("report", type=Path)
    deepspeed_discover.add_argument("--json-out", type=Path, required=True)

    unstructured_discover = commands.add_parser(
        "unstructured-discover-import",
        help="convert portable Unstructured document partition rollup JSON into RELAI discover audit",
    )
    unstructured_discover.add_argument("report", type=Path)
    unstructured_discover.add_argument("--json-out", type=Path, required=True)

    chroma_discover = commands.add_parser(
        "chroma-discover-import",
        help="convert portable Chroma collection segment rollup JSON into RELAI discover audit",
    )
    chroma_discover.add_argument("report", type=Path)
    chroma_discover.add_argument("--json-out", type=Path, required=True)

    qdrant_discover = commands.add_parser(
        "qdrant-discover-import",
        help="convert portable Qdrant payload index rollup JSON into RELAI discover audit",
    )
    qdrant_discover.add_argument("report", type=Path)
    qdrant_discover.add_argument("--json-out", type=Path, required=True)

    lancedb_discover = commands.add_parser(
        "lancedb-discover-import",
        help="convert portable LanceDB table fragment rollup JSON into RELAI discover audit",
    )
    lancedb_discover.add_argument("report", type=Path)
    lancedb_discover.add_argument("--json-out", type=Path, required=True)

    weaviate_discover = commands.add_parser(
        "weaviate-discover-import",
        help="convert portable Weaviate class shard rollup JSON into RELAI discover audit",
    )
    weaviate_discover.add_argument("report", type=Path)
    weaviate_discover.add_argument("--json-out", type=Path, required=True)

    milvus_discover = commands.add_parser(
        "milvus-discover-import",
        help="convert portable Milvus partition segment flush rollup JSON into RELAI discover audit",
    )
    milvus_discover.add_argument("report", type=Path)
    milvus_discover.add_argument("--json-out", type=Path, required=True)

    mem0_discover = commands.add_parser(
        "mem0-discover-import",
        help="convert portable mem0 memory slot retention rollup JSON into RELAI discover audit",
    )
    mem0_discover.add_argument("report", type=Path)
    mem0_discover.add_argument("--json-out", type=Path, required=True)

    zep_discover = commands.add_parser(
        "zep-discover-import",
        help="convert portable Zep session episode graph rollup JSON into RELAI discover audit",
    )
    zep_discover.add_argument("report", type=Path)
    zep_discover.add_argument("--json-out", type=Path, required=True)

    graphiti_discover = commands.add_parser(
        "graphiti-discover-import",
        help="convert portable Graphiti episode entity merge rollup JSON into RELAI discover audit",
    )
    graphiti_discover.add_argument("report", type=Path)
    graphiti_discover.add_argument("--json-out", type=Path, required=True)

    graphrag_discover = commands.add_parser(
        "graphrag-discover-import",
        help="convert portable GraphRAG community report rollup JSON into RELAI discover audit",
    )
    graphrag_discover.add_argument("report", type=Path)
    graphrag_discover.add_argument("--json-out", type=Path, required=True)

    llm_graph_builder_discover = commands.add_parser(
        "llm-graph-builder-discover-import",
        help=(
            "convert portable LLM Graph Builder per-chunk ingest rollup JSON "
            "into RELAI discover audit"
        ),
    )
    llm_graph_builder_discover.add_argument("report", type=Path)
    llm_graph_builder_discover.add_argument("--json-out", type=Path, required=True)

    lightrag_discover = commands.add_parser(
        "lightrag-discover-import",
        help="convert portable LightRAG community cluster rollup JSON into RELAI discover audit",
    )
    lightrag_discover.add_argument("report", type=Path)
    lightrag_discover.add_argument("--json-out", type=Path, required=True)

    letta_discover = commands.add_parser(
        "letta-discover-import",
        help="convert portable Letta core memory block rollup JSON into RELAI discover audit",
    )
    letta_discover.add_argument("report", type=Path)
    letta_discover.add_argument("--json-out", type=Path, required=True)

    cognee_discover = commands.add_parser(
        "cognee-discover-import",
        help="convert portable Cognee ingest node graph rollup JSON into RELAI discover audit",
    )
    cognee_discover.add_argument("report", type=Path)
    cognee_discover.add_argument("--json-out", type=Path, required=True)

    crawl4ai_discover = commands.add_parser(
        "crawl4ai-discover-import",
        help="convert portable Crawl4AI session URL rollup JSON into RELAI discover audit",
    )
    crawl4ai_discover.add_argument("report", type=Path)
    crawl4ai_discover.add_argument("--json-out", type=Path, required=True)

    firecrawl_discover = commands.add_parser(
        "firecrawl-discover-import",
        help="convert portable Firecrawl crawl page rollup JSON into RELAI discover audit",
    )
    firecrawl_discover.add_argument("report", type=Path)
    firecrawl_discover.add_argument("--json-out", type=Path, required=True)

    guidance_discover = commands.add_parser(
        "guidance-discover-import",
        help="convert portable Guidance template rollup JSON into RELAI discover audit",
    )
    guidance_discover.add_argument("report", type=Path)
    guidance_discover.add_argument("--json-out", type=Path, required=True)

    rsi_eval_discover = commands.add_parser(
        "rsi-eval-discover-import",
        help="convert portable RSI Eval trial summary JSON into RELAI discover audit",
    )
    rsi_eval_discover.add_argument("report", type=Path)
    rsi_eval_discover.add_argument("--json-out", type=Path, required=True)

    harness_eval_verdict_discover = commands.add_parser(
        "harness-eval-verdict-discover-import",
        help="convert portable harness eval verdict summary JSON into RELAI discover audit",
    )
    harness_eval_verdict_discover.add_argument("report", type=Path)
    harness_eval_verdict_discover.add_argument("--json-out", type=Path, required=True)

    dab_discover = commands.add_parser(
        "dab-discover-import",
        help="convert portable DataAgentBench validation summary JSON into RELAI discover audit",
    )
    dab_discover.add_argument("report", type=Path)
    dab_discover.add_argument("--json-out", type=Path, required=True)

    browsecomp_discover = commands.add_parser(
        "browsecomp-discover-import",
        help="convert portable BrowseComp-Plus deep-research summary JSON into RELAI discover audit",
    )
    browsecomp_discover.add_argument("report", type=Path)
    browsecomp_discover.add_argument("--json-out", type=Path, required=True)

    skillevaluator_discover = commands.add_parser(
        "skillevaluator-discover-import",
        help="convert portable SkillEvaluator validation summary JSON into RELAI discover audit",
    )
    skillevaluator_discover.add_argument("report", type=Path)
    skillevaluator_discover.add_argument("--json-out", type=Path, required=True)

    cloudflare_security = commands.add_parser(
        "cloudflare-security-audit-import",
        help="convert Cloudflare security-audit findings.json into RELAI discover shape",
    )
    cloudflare_security.add_argument("findings", type=Path)
    cloudflare_security.add_argument("--json-out", type=Path, required=True)

    verdict_discover = commands.add_parser(
        "verdict-discover-import",
        help="convert portable Verdict QA finding rollup JSON into RELAI discover audit",
    )
    verdict_discover.add_argument("report", type=Path)
    verdict_discover.add_argument("--json-out", type=Path, required=True)

    abstain_discover = commands.add_parser(
        "abstain-discover-import",
        help="convert portable abstain/false-success case rollup into RELAI discover audit",
    )
    abstain_discover.add_argument("report", type=Path)
    abstain_discover.add_argument("--json-out", type=Path, required=True)

    acg_discover = commands.add_parser(
        "acg-discover-import",
        help="convert portable Agent Context Graph benchmark summary into RELAI discover audit",
    )
    acg_discover.add_argument("report", type=Path)
    acg_discover.add_argument("--json-out", type=Path, required=True)

    evidence_ledger_baseline = commands.add_parser(
        "evidence-ledger-baseline",
        help="run evidence-ledgers verifier (abstain/failure/success) on synthetic cases",
    )
    evidence_ledger_baseline.add_argument("--inputs", type=Path, required=True)
    evidence_ledger_baseline.add_argument("--json-out", type=Path, required=True)

    evidence_ledger_score = commands.add_parser(
        "evidence-ledger-score",
        help="score predictions against labels for evidence-ledgers Mini",
    )
    evidence_ledger_score.add_argument("--inputs", type=Path, required=True)
    evidence_ledger_score.add_argument("--labels", type=Path, required=True)
    evidence_ledger_score.add_argument("predictions", type=Path)
    evidence_ledger_score.add_argument("--json-out", type=Path, required=True)

    harness_import_harbor = commands.add_parser(
        "harness-import-harbor-paired",
        help="convert Harbor paired trial metrics into harness-benchmark JSON",
    )
    harness_import_harbor.add_argument("export", type=Path)
    harness_import_harbor.add_argument("--json-out", type=Path, required=True)

    harness_benchmark = commands.add_parser(
        "harness-benchmark",
        help="compare repeated paired harness results for success, cost, and duration",
    )
    harness_benchmark.add_argument("benchmark", type=Path)
    harness_benchmark.add_argument("--json-out", type=Path)
    harness_benchmark.add_argument("--html-out", type=Path)
    harness_benchmark.add_argument(
        "--bootstrap", type=int, default=2_000,
        help="hierarchical paired bootstrap draws (minimum 100)",
    )
    harness_benchmark.add_argument(
        "--seed", type=int, default=42, help="seed for paired bootstrap sampling"
    )

    branch_search = commands.add_parser(
        "branch-search-benchmark",
        help="measure visible branch-selection quality and cost in GCPU results",
    )
    branch_search.add_argument("results", type=Path)
    branch_search.add_argument("--json-out", type=Path)
    branch_search.add_argument("--html-out", type=Path)
    branch_search.add_argument(
        "--bootstrap", type=int, default=10_000,
        help="paired task bootstrap draws for the selected-minus-greedy interval (minimum 100)",
    )
    branch_search.add_argument(
        "--seed", type=int, default=42, help="seed for paired task bootstrap sampling"
    )

    sequential_benchmark = commands.add_parser(
        "harness-sequence-benchmark",
        help="compare paired adaptive harness runs over ordered task sequences",
    )
    sequential_benchmark.add_argument("benchmark", type=Path)
    sequential_benchmark.add_argument("--json-out", type=Path)
    sequential_benchmark.add_argument("--html-out", type=Path)
    sequential_benchmark.add_argument(
        "--bootstrap", type=int, default=2_000,
        help="repository-cluster bootstrap draws (minimum 100)",
    )
    sequential_benchmark.add_argument(
        "--seed", type=int, default=42, help="seed for paired bootstrap sampling"
    )

    scbench_trajectory = commands.add_parser(
        "scbench-trajectory",
        help="report per-problem checkpoint changes from SlopCodeBench results",
    )
    scbench_trajectory.add_argument("results", type=Path)
    scbench_trajectory.add_argument("--json-out", type=Path)
    scbench_trajectory.add_argument("--html-out", type=Path)

    harness2_import = commands.add_parser(
        "harness-import-harness2",
        help="convert TraceBench import manifests assembled from Harness² runs",
    )
    harness2_import.add_argument("summaries", type=Path, nargs="+")
    harness2_import.add_argument(
        "--manifest",
        type=Path,
        help="join native Harness² summary.json files with independent measurements",
    )
    harness2_import.add_argument("--id", required=True)
    harness2_import.add_argument("--benchmark", required=True)
    harness2_import.add_argument("--model", required=True)
    harness2_import.add_argument("--baseline", required=True)
    harness2_import.add_argument("--candidate", required=True)
    harness2_import.add_argument("--json-out", type=Path, required=True)

    harness2_template = commands.add_parser(
        "harness2-manifest-template",
        help="create a digest-bound measurement manifest template from native Harness² summaries",
    )
    harness2_template.add_argument("summaries", type=Path, nargs="+")
    harness2_template.add_argument("--json-out", type=Path, required=True)

    retrieval_benchmark = commands.add_parser(
        "retrieval-benchmark", help="measure local retrieval quality and context cost"
    )
    retrieval_benchmark.add_argument("benchmark", type=Path)
    retrieval_benchmark.add_argument(
        "--results-json",
        type=Path,
        help="score ranked chunk IDs exported by another retriever instead of using SQLite FTS5",
    )

    archive_benchmark = commands.add_parser(
        "archive-benchmark",
        help="measure trace archive size, runtime, exact restore, and model storage",
    )
    archive_benchmark.add_argument("input", type=Path, help="one trace/log file or a directory of files")
    archive_benchmark.add_argument(
        "--include-ilogs",
        action="store_true",
        help="run optional local ilogs compression; first use may download model weights",
    )
    archive_benchmark.add_argument(
        "--ilogs-coder", choices=("default", "long"), default="default",
        help="ilogs model choice when --include-ilogs is set",
    )
    archive_benchmark.add_argument(
        "--ilogs-device", choices=("auto", "cpu", "mps", "cuda"),
        help="override ilogs device selection; use cpu if Metal fails its device self-test",
    )
    archive_benchmark.add_argument(
        "--model-bytes", type=int,
        help="override the documented ilogs model storage estimate",
    )
    archive_benchmark.add_argument(
        "--model-share-count", type=int, default=1,
        help="number of benchmark sets that share one model copy",
    )
    archive_benchmark.add_argument("--json-out", type=Path)
    archive_benchmark.add_argument("--html-out", type=Path)
    hindsight_report = commands.add_parser(
        "hindsight-session-report",
        help="summarize local Hindsight session feedback, memory counts, and reported usage",
    )
    hindsight_report.add_argument(
        "sessions",
        nargs="+",
        type=Path,
        help="one or more Hindsight SessionDetail JSON exports",
    )
    hindsight_report.add_argument("--json-out", type=Path)
    hindsight_report.add_argument("--html-out", type=Path)
    hindsight_report.add_argument(
        "--bootstrap", type=int, default=2_000,
        help="session-cluster bootstrap draws for feedback-rate intervals (minimum 100)",
    )
    hindsight_report.add_argument(
        "--seed", type=int, default=42, help="seed for session-cluster bootstrap sampling"
    )
    hindsight_benchmark = commands.add_parser(
        "hindsight-benchmark-report",
        help="summarize an offline Hindsight benchmark results snapshot",
    )
    hindsight_benchmark.add_argument("results", type=Path)
    hindsight_benchmark.add_argument("--json-out", type=Path)
    hindsight_benchmark.add_argument("--html-out", type=Path)
    freehand_report = commands.add_parser(
        "freehand-session-report",
        help="summarize local FreeHand usage and check reported session budgets",
    )
    freehand_report.add_argument(
        "session", type=Path, help="local FreeHand session directory"
    )
    freehand_report.add_argument("--max-input-tokens", type=int)
    freehand_report.add_argument("--max-output-tokens", type=int)
    freehand_report.add_argument("--max-cost-usd", type=float)
    freehand_report.add_argument("--max-elapsed-seconds", type=float)
    freehand_report.add_argument("--max-tool-calls", type=int)
    freehand_report.add_argument("--json-out", type=Path)
    freehand_report.add_argument("--html-out", type=Path)
    context_mode_report = commands.add_parser(
        "context-mode-report",
        help="summarize or compare Context Mode offline benchmark exports",
    )
    context_mode_report.add_argument("baseline", type=Path)
    context_mode_report.add_argument("--candidate", type=Path)
    context_mode_report.add_argument("--json-out", type=Path)
    context_mode_report.add_argument("--html-out", type=Path)
    context_mode_report.add_argument(
        "--bootstrap",
        type=int,
        default=0,
        metavar="DRAWS",
        help="add descriptive 95 percent hierarchical bootstrap intervals (minimum 100 draws)",
    )
    context_mode_report.add_argument("--seed", type=int, default=42, help="bootstrap random seed")
    retrieval_benchmark.add_argument("--json-out", type=Path)
    retrieval_benchmark.add_argument("--html-out", type=Path)
    retrieval_benchmark.add_argument(
        "--include-query-text",
        action="store_true",
        help="include benchmark queries in reports, which may expose private data",
    )

    score = commands.add_parser("score", help="run deterministic assertions against a trace export")
    score.add_argument("--suite", required=True, type=Path)
    score.add_argument("--traces", required=True, type=Path)
    score.add_argument("--json-out", type=Path)
    score.add_argument("--html-out", type=Path)
    score.add_argument("--junit-out", type=Path, help="write a CI-friendly JUnit XML report")
    score.add_argument("--redact-key", action="append", default=[], help="attribute key to redact in reports; repeat as needed")

    comparison = commands.add_parser("compare", help="compare baseline and candidate trace exports")
    comparison.add_argument("--suite", required=True, type=Path)
    comparison.add_argument("--baseline", required=True, type=Path)
    comparison.add_argument("--candidate", required=True, type=Path)
    comparison.add_argument("--json-out", type=Path)
    comparison.add_argument("--html-out", type=Path)
    comparison.add_argument("--junit-out", type=Path, help="write a CI-friendly JUnit XML report")
    comparison.add_argument("--redact-key", action="append", default=[], help="attribute key to redact in reports; repeat as needed")

    report_diff = commands.add_parser(
        "diff-reports",
        help="compare two saved TraceBench score reports without reopening trace exports",
    )
    report_diff.add_argument("baseline", type=Path, help="earlier score JSON report")
    report_diff.add_argument("candidate", type=Path, help="later score JSON report")
    report_diff.add_argument("--json-out", type=Path)
    report_diff.add_argument("--html-out", type=Path)
    report_diff.add_argument("--junit-out", type=Path, help="write a CI-friendly JUnit XML report")
    report_diff.add_argument("--bootstrap", type=int, default=2_000, help="paired case bootstrap draws")
    report_diff.add_argument("--seed", type=int, default=42, help="paired case bootstrap seed")

    triage = commands.add_parser(
        "triage",
        help="aggregate recurring candidate assertion failures across comparison reports",
    )
    triage.add_argument(
        "reports",
        nargs="+",
        type=Path,
        help="two or more TraceBench comparison JSON reports",
    )
    triage.add_argument("--json-out", type=Path)
    triage.add_argument("--html-out", type=Path)
    triage.add_argument(
        "--include-case-ids",
        action="store_true",
        help="include up to 25 case IDs per pattern; case IDs may contain sensitive data",
    )
    return parser


def _emit(report: dict, json_path: Path | None, html_path: Path | None, junit_path: Path | None) -> None:
    outputs = (
        ("JSON", write_json, json_path),
        ("HTML", write_html, html_path),
        ("JUnit XML", write_junit, junit_path),
    )
    for label, writer, path in outputs:
        if path is None:
            continue
        try:
            writer(report, path)
        except OSError as exc:
            reason = exc.strerror or "filesystem error"
            raise InputError(f"cannot write {label} report {path}: {reason}") from exc
    print(json.dumps(report["summary"], sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "capabilities":
            print(json.dumps(capabilities(), sort_keys=True, separators=(",", ":")))
            return 0
        if args.command == "noca-import":
            if _same_path(args.events, args.atif_out):
                raise InputError("ATIF output must not overwrite the NOCA event input")
            if args.result is not None and _same_path(args.result, args.atif_out):
                raise InputError("ATIF output must not overwrite the NOCA result input")
            payload = noca_to_atif(
                args.events,
                case_id=args.case_id,
                task_id=args.task_id,
                result_path=args.result,
            )
            try:
                args.atif_out.parent.mkdir(parents=True, exist_ok=True)
                if args.atif_out.is_dir():
                    raise InputError(f"cannot write ATIF output {args.atif_out}: Is a directory")
                write_atomic(args.atif_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write ATIF output {args.atif_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "case_id": args.case_id,
                "out": str(args.atif_out),
            }, sort_keys=True))
            return 0
        if args.command == "worktree-audit":
            report = audit_worktrees(args.manifest, args.repo)
            if args.json_out:
                if _same_path(args.json_out, args.manifest):
                    raise InputError("JSON report path must not replace the manifest")
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write worktree audit report: {reason}") from exc
            print(json.dumps(report, sort_keys=True))
            return 0 if report["status"] == "pass" else 1
        if args.command == "worktree-plan":
            report = audit_worktree_plan(args.manifest)
            if args.json_out:
                if _same_path(args.json_out, args.manifest):
                    raise InputError("JSON report path must not replace the manifest")
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write worktree plan report: {reason}") from exc
            print(json.dumps(report, sort_keys=True))
            return 1 if args.fail_on_overlap and report["planned_scope_risks"] else 0
        if args.command == "triage":
            _validate_output_paths(
                args.json_out,
                args.html_out,
                None,
                {f"--report-{index}": path for index, path in enumerate(args.reports, start=1)},
            )
            report = triage_comparisons(args.reports, include_case_ids=args.include_case_ids)
            try:
                if args.json_out:
                    write_json(report, args.json_out)
                if args.html_out:
                    write_atomic(args.html_out, render_triage_html(report))
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write triage report: {reason}") from exc
            print(json.dumps({
                "suite_id": report["suite_id"],
                "run_count": report["run_count"],
                "candidate_issue_pattern_count": report["candidate_issue_pattern_count"],
                "candidate_issue_case_occurrences": report["candidate_issue_case_occurrences"],
            }, sort_keys=True))
            return 0
        if args.command == "validate":
            traces = load_trace_file(args.traces)
            print(json.dumps({
                "status": "valid",
                "traces": len(traces),
                "spans": sum(len(trace.spans) for trace in traces),
                "cases": sorted(trace.case_id for trace in traces if trace.case_id),
                "format": traces[0].source_format if traces else "unknown",
                "trajectories": len(traces) if traces and traces[0].source_format == "atif-v2" else 0,
                "runs": len(traces) if traces and traces[0].source_format == "ag-ui-v1" else 0,
                "sessions": len({trace.session_id for trace in traces if trace.session_id}),
            }, sort_keys=True))
            return 0
        if args.command == "evaluation-events":
            _validate_output_paths(args.json_out, None, None, {"--logs": args.logs})
            report = summarize_evaluation_events(args.logs)
            if args.json_out:
                write_json(report, args.json_out)
                print(json.dumps({"status": "written", "event_count": report["event_count"]}, sort_keys=True))
            else:
                print(json.dumps(report, indent=2, sort_keys=True))
            return 0
        if args.command in ("genai-token-metrics", "genai-metrics"):
            _validate_output_paths(args.json_out, None, None, {"--metrics": args.metrics})
            report = summarize_genai_metrics(args.metrics)
            if args.json_out:
                write_json(report, args.json_out)
                print(json.dumps({
                    "status": "written",
                    "data_point_count": report["data_point_count"],
                    "legacy_metric_count": report["legacy_metric_count"],
                }, sort_keys=True))
            else:
                print(json.dumps(report, indent=2, sort_keys=True))
            return 0
        if args.command == "evaluation-events-export":
            _validate_output_paths(
                args.otlp_out, None, None, {"--score-report": args.report}
            )
            payload = export_score_report(args.report)
            try:
                write_json(payload, args.otlp_out)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write OTLP evaluation events: {reason}") from exc
            print(json.dumps({
                "status": "written",
                "event_count": len(payload["resourceLogs"][0]["scopeLogs"][0]["logRecords"]),
                "out": str(args.otlp_out),
            }, sort_keys=True))
            return 0
        if args.command == "openai-outcomes":
            _validate_output_paths(args.json_out, None, None, {"--events": args.events})
            report = summarize_openai_outcomes(args.events)
            if args.json_out:
                write_json(report, args.json_out)
                print(json.dumps({
                    "status": "written",
                    "evaluation_count": report["evaluation_count"],
                    "outcome_count": report["outcome_count"],
                    "incomplete_outcome_count": report["incomplete_outcome_count"],
                }, sort_keys=True))
            else:
                print(json.dumps(report, indent=2, sort_keys=True))
            return int(args.fail_on_incomplete and report["incomplete_outcome_count"] > 0)
        if args.command == "validate-suite":
            suite = load_suite(args.suite)
            print(json.dumps({
                "status": "valid",
                "suite_id": suite["id"],
                "cases": len(suite["cases"]),
                "assertions": sum(len(case["assertions"]) for case in suite["cases"]),
            }, sort_keys=True))
            return 0
        if args.command == "skill-audit-hash":
            from .skill_audit_freshness import skill_directory_digest

            print(json.dumps(skill_directory_digest(args.skill_dir), sort_keys=True))
            return 0
        if args.command == "skill-audit-keygen":
            from .skill_audit_freshness import generate_skill_audit_keypair

            if _same_path(args.private_key_out, args.public_key_out):
                raise InputError("private and public key outputs must be different files")
            for label, path in (
                ("private key", args.private_key_out),
                ("public key", args.public_key_out),
            ):
                if path.exists() or path.is_symlink():
                    raise InputError(f"{label} output already exists: {path}")
            keys = generate_skill_audit_keypair(
                args.private_key_out, args.public_key_out
            )
            print(
                json.dumps(
                    {
                        **keys,
                        "private_key_out": str(args.private_key_out),
                        "public_key_out": str(args.public_key_out),
                    },
                    sort_keys=True,
                )
            )
            return 0
        if args.command == "skill-audit-sign":
            from .skill_audit_freshness import sign_skill_audit_manifest

            _validate_output_paths(
                args.json_out,
                None,
                None,
                {"manifest": args.manifest, "private key": args.private_key},
            )
            attestation = sign_skill_audit_manifest(
                args.manifest,
                args.skills_root,
                args.private_key,
                key_id=args.key_id,
                source_repository=args.source_repository,
                source_commit=args.source_commit,
            )
            try:
                write_json(attestation, args.json_out)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write skill audit signature: {reason}") from exc
            print(
                json.dumps(
                    {
                        "status": "signed",
                        "key_id": attestation["key_id"],
                        "out": str(args.json_out),
                    },
                    sort_keys=True,
                )
            )
            return 0
        if args.command == "skill-audit-check":
            from .skill_audit_freshness import check_skill_audit_freshness

            if args.json_out is not None:
                try:
                    root = args.skills_root.resolve(strict=True)
                    output = args.json_out.resolve()
                except OSError as exc:
                    raise InputError(f"cannot resolve report path: {exc}") from exc
                if output == root or root in output.parents:
                    raise InputError("JSON output must be outside the skills root")
            _validate_output_paths(
                args.json_out,
                None,
                None,
                {
                    "audit manifest": args.manifest,
                    **({"trust policy": args.policy} if args.policy else {}),
                    **({"signature": args.signature} if args.signature else {}),
                },
            )
            if args.signature is not None and args.policy is None:
                raise InputError("--signature requires --policy with trusted_signers")
            if (args.expected_source_repository is None) != (
                args.expected_source_commit is None
            ):
                raise InputError(
                    "expected source repository and commit must be supplied together"
                )
            if args.signature is None and args.expected_source_repository is not None:
                raise InputError("expected source fields require --signature")
            report = check_skill_audit_freshness(
                args.manifest,
                args.skills_root,
                policy_path=args.policy,
                signature_path=args.signature,
                expected_source_repository=args.expected_source_repository,
                expected_source_commit=args.expected_source_commit,
            )
            if args.json_out is not None:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write skill audit report: {reason}"
                    ) from exc
                print(
                    json.dumps(
                        {
                            "status": report["status"],
                            "skill_count": report["summary"]["skill_count"],
                            "out": str(args.json_out),
                        },
                        sort_keys=True,
                    )
                )
            else:
                print(json.dumps(report, indent=2, sort_keys=True))
            return 0 if report["status"] == "pass" else 1
        if args.command == "context-benchmark":
            _validate_output_paths(
                args.json_out, args.html_out, None,
                {"--benchmark": args.benchmark},
            )
            report = evaluate_benchmark(
                load_benchmark(args.benchmark),
                tokenizer=args.tokenizer,
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write JSON report {args.json_out}: {reason}"
                    ) from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_context_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write HTML report {args.html_out}: {reason}"
                    ) from exc
            print(json.dumps({
                "benchmark_id": report["benchmark_id"],
                "baseline": report["baseline"],
                "strategies": report["strategies"],
                "paired_case_bootstrap": report["paired_case_bootstrap"],
                "gate": report["gate"],
            }, sort_keys=True))
            return 0 if report["gate"]["status"] == "pass" else 1
        if args.command == "context-augment-log-dedupe":
            _validate_output_paths(None, None, None, {"--benchmark": args.benchmark})
            if _same_path(args.benchmark, args.out):
                raise InputError("output path must differ from input benchmark")
            source = load_benchmark(args.benchmark)
            augmented = augment_benchmark_with_log_dedupe(source)
            try:
                write_json(augmented, args.out)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write augmented benchmark {args.out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "cases": len(augmented["cases"]),
                "strategies": sorted(next(iter(augmented["cases"]))["strategies"]),
                "out": str(args.out),
            }, sort_keys=True))
            return 0
        if args.command == "context-pr-evidence":
            _validate_output_paths(None, None, None, {"--benchmark": args.benchmark})
            report = evaluate_benchmark(
                load_benchmark(args.benchmark),
                tokenizer=args.tokenizer,
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            markdown = render_context_validation_markdown(report)
            if args.markdown_out:
                try:
                    write_atomic(args.markdown_out, markdown + "\n")
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write markdown report {args.markdown_out}: {reason}"
                    ) from exc
            print(markdown)
            return 0 if report["gate"]["status"] == "pass" else 1
        if args.command == "review-benchmark":
            _validate_output_paths(
                args.json_out,
                args.html_out,
                None,
                {"--benchmark": args.benchmark, "--results": args.results},
            )
            benchmark = load_review_benchmark(args.benchmark)
            results = load_review_results(args.results, benchmark)
            report = evaluate_review_benchmark(benchmark, results)
            try:
                if args.json_out:
                    write_json(report, args.json_out)
                if args.html_out:
                    write_atomic(args.html_out, render_review_benchmark_html(report))
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write review benchmark report: {reason}") from exc
            print(json.dumps(redact({
                "benchmark_id": report["benchmark_id"],
                "reviewers": report["reviewers"],
            }), sort_keys=True))
            return 0
        if args.command == "scbench-trajectory":
            if args.json_out is None and args.html_out is None:
                raise InputError("scbench-trajectory requires --json-out or --html-out")
            _validate_output_paths(
                args.json_out,
                args.html_out,
                None,
                {"--results": args.results},
            )
            report = load_scbench_trajectory(args.results)
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write JSON report {args.json_out}: {reason}"
                    ) from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_scbench_trajectory_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write HTML report {args.html_out}: {reason}"
                    ) from exc
            print(
                json.dumps(
                    {
                            "problem_count": len(report["problems"]),
                        "row_count": report["row_count"],
                        "status": "ok",
                    },
                    sort_keys=True,
                )
            )
            return 0
        if args.command == "review-trajectory":
            _validate_output_paths(
                args.json_out,
                args.html_out,
                None,
                {"--manifest": args.manifest},
            )
            report = load_review_trajectory(args.manifest)
            try:
                if args.json_out:
                    write_json(report, args.json_out)
                if args.html_out:
                    write_atomic(args.html_out, render_review_trajectory_html(report))
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write review trajectory report: {reason}") from exc
            print(json.dumps({
                "trajectory_id": report["trajectory_id"],
                "checkpoint_count": len(report["checkpoints"]),
                "reviewers": sorted({
                    reviewer["reviewer"]
                    for checkpoint in report["checkpoints"]
                    for reviewer in checkpoint["reviewers"]
                }),
            }, sort_keys=True))
            return 0
        if args.command == "review-import-ocr":
            _validate_output_paths(
                args.out,
                None,
                None,
                {"--benchmark": args.benchmark, "--report": args.report},
            )
            benchmark = load_review_benchmark(args.benchmark)
            results = import_open_code_review_report(
                args.report,
                benchmark,
                reviewer=args.reviewer,
                run_id=args.run_id,
            )
            try:
                write_json(results, args.out)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write imported review results: {reason}") from exc
            run = results["runs"][0]
            print(json.dumps({
                "benchmark_id": results["benchmark_id"],
                "run_id": run["id"],
                "reviewer": run["reviewer"],
                "findings": len(run["findings"]),
                "reported_files_reviewed": run["reported_files_reviewed"],
                "results": str(args.out),
            }, sort_keys=True))
            return 0
        if args.command == "context-relai-export":
            _validate_output_paths(args.json_out, None, None, {"--benchmark": args.benchmark})
            benchmark = load_benchmark(args.benchmark)
            report = evaluate_benchmark(
                benchmark,
                tokenizer=args.tokenizer,
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            audit = export_relai_trace_audit(report, benchmark)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "autofa-discover-import":
            _validate_output_paths(args.json_out, None, None, {"--export": args.export})
            try:
                raw = json.loads(
                    args.export.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read autofa discover export {args.export}: {exc}") from exc
            audit = relai_audit_from_autofa_discover(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "discover-ship-gate":
            _validate_output_paths(args.json_out, None, None, {"audit": args.audit})
            try:
                raw = json.loads(
                    args.audit.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read discover audit {args.audit}: {exc}") from exc
            receipt = grade_relai_discover_for_ship(raw)
            body = {
                "schema_version": 1,
                "producer": "tracebench.discover-ship-gate",
                "decision": receipt.decision,
                "passed": receipt.passed,
                "reasons": receipt.reasons,
                "high_confidence_findings": receipt.high_confidence_findings,
            }
            if args.json_out:
                try:
                    write_atomic(args.json_out, json.dumps(body, indent=2, sort_keys=True) + "\n")
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write ship receipt {args.json_out}: {reason}"
                    ) from exc
            print(json.dumps({
                "status": "ok" if receipt.passed else "fail",
                "decision": receipt.decision,
                "passed": receipt.passed,
            }, sort_keys=True))
            return 0 if receipt.passed else 1
        if args.command == "agent-crop-discover-import":
            _validate_output_paths(args.json_out, None, None, {"--events": args.events})
            try:
                payload_text = args.events.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                raise InputError(f"cannot read agent-crop events {args.events}: {exc}") from exc
            audit = relai_audit_from_agent_crop_events(
                payload_text,
                export_id=args.export_id,
            )
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "tinman-openclaw-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read tinman openclaw report {args.report}: {exc}") from exc
            audit = relai_audit_from_tinman_openclaw_report(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "general-case-context-import":
            _validate_output_paths(args.json_out, None, None, {"dataset": args.dataset})
            cases = load_general_case_jsonl(args.dataset)
            benchmark = general_cases_to_context_benchmark(
                cases,
                benchmark_id=args.benchmark_id,
            )
            payload = json.dumps(benchmark, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write context benchmark {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "cases": len(cases),
                "benchmark_id": args.benchmark_id,
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "mcpmark-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read mcpmark report {args.report}: {exc}") from exc
            audit = relai_audit_from_mcpmark_report(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "evalview-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read evalview diff report {args.report}: {exc}") from exc
            audit = relai_audit_from_evalview_diff(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "agent-skills-eval-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read agent-skills-eval report {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_agent_skills_eval_report(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "skillgrade-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read skillgrade summary report {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_skillgrade_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "harbor-run-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read harbor run summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_harbor_run_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "inspect-eval-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read inspect run summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_inspect_run_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "langextract-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read langextract run summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_langextract_run_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "bloom-rollout-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read bloom run summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_bloom_run_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "tau2-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read tau2 run summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_tau2_run_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "claw-eval-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read claw-eval Pass^3 summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_claw_eval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "frontier-harness-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read frontier harness summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_frontier_harness_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "sanityharness-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read sanity harness summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_sanityharness_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "resolvelab-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read resolvelab summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_resolvelab_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "tracely-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read tracely gate manifest {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_tracely_gate(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "tracerecheck-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read tracerecheck recheck report {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_tracerecheck_recheck(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "aec-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read agent eval contract bundle {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_aec_bundle(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "teb-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read tool eval bench summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_teb_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "waza-discover-import":
            from .waza_discover_import import relai_audit_from_waza_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read waza eval summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_waza_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "kitaru-discover-import":
            from .kitaru_discover_import import relai_audit_from_kitaru_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read kitaru eval summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_kitaru_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "vercel-agent-eval-discover-import":
            from .vercel_agent_eval_discover_import import relai_audit_from_vercel_agent_eval_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read vercel agent eval summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_vercel_agent_eval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "parsebench-discover-import":
            from .parsebench_discover_import import relai_audit_from_parsebench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read parsebench summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_parsebench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "roller-bench-discover-import":
            from .roller_bench_discover_import import relai_audit_from_roller_bench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read roller bench summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_roller_bench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "assert-eval-discover-import":
            from .assert_eval_discover_import import relai_audit_from_assert_eval_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read assert eval summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_assert_eval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "waku-gate-discover-import":
            from .waku_gate_discover_import import relai_audit_from_waku_gate_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read waku gate summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_waku_gate_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "hindsight-session-discover-import":
            from .hindsight_session_discover_import import (
                relai_audit_from_hindsight_session_summary,
            )

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read hindsight session summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_hindsight_session_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "safelabs-eval-discover-import":
            from .safelabs_eval_discover_import import relai_audit_from_safelabs_asi_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read safelabs asi summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_safelabs_asi_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "clawprobench-discover-import":
            from .clawprobench_discover_import import relai_audit_from_clawprobench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read clawprobench summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_clawprobench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "pinchbench-discover-import":
            from .pinchbench_discover_import import relai_audit_from_pinchbench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read pinchbench summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_pinchbench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "seclaw-discover-import":
            from .seclaw_discover_import import relai_audit_from_seclaw_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read seclaw summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_seclaw_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "adr-detector-discover-import":
            from .adr_detector_discover_import import relai_audit_from_adr_detector_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read adr detector summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_adr_detector_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "kevlar-discover-import":
            from .kevlar_discover_import import relai_audit_from_kevlar_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read kevlar summary {args.report}: {exc}") from exc
            audit = relai_audit_from_kevlar_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "adr-bench-run-discover-import":
            from .adr_bench_run_discover_import import relai_audit_from_adr_bench_run_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read adr bench run summary {args.report}: {exc}") from exc
            audit = relai_audit_from_adr_bench_run_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "aicgseceval-discover-import":
            from .aicgseceval_discover_import import relai_audit_from_aicgseceval_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read aicgseceval summary {args.report}: {exc}") from exc
            audit = relai_audit_from_aicgseceval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "cyberplayground-discover-import":
            from .cyberplayground_discover_import import relai_audit_from_cyberplayground_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read cyberplayground summary {args.report}: {exc}") from exc
            audit = relai_audit_from_cyberplayground_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "cyberplayground-web-discover-import":
            from .cyberplayground_web_discover_import import relai_audit_from_cyberplayground_web_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read cyberplayground web summary {args.report}: {exc}") from exc
            audit = relai_audit_from_cyberplayground_web_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "skillsbench-discover-import":
            from .skillsbench_discover_import import relai_audit_from_skillsbench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read skillsbench summary {args.report}: {exc}") from exc
            audit = relai_audit_from_skillsbench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "futureagi-discover-import":
            from .futureagi_discover_import import relai_audit_from_futureagi_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read Future AGI summary {args.report}: {exc}") from exc
            audit = relai_audit_from_futureagi_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write RELAI audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "nemogym-discover-import":
            from .nemogym_discover_import import relai_audit_from_nemogym_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read nemogym summary {args.report}: {exc}") from exc
            audit = relai_audit_from_nemogym_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agentenv-discover-import":
            from .agentenv_discover_import import relai_audit_from_agentenv_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agentenv summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agentenv_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "clawbench-discover-import":
            from .clawbench_discover_import import relai_audit_from_clawbench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read clawbench summary {args.report}: {exc}") from exc
            audit = relai_audit_from_clawbench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "pandaprobe-discover-import":
            from .pandaprobe_discover_import import relai_audit_from_pandaprobe_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read pandaprobe summary {args.report}: {exc}") from exc
            audit = relai_audit_from_pandaprobe_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "traceroot-discover-import":
            from .traceroot_discover_import import relai_audit_from_traceroot_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read traceroot summary {args.report}: {exc}") from exc
            audit = relai_audit_from_traceroot_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agentstrace-discover-import":
            from .agentstrace_discover_import import relai_audit_from_agentstrace_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agentstrace summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agentstrace_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agentrail-discover-import":
            from .agentrail_discover_import import relai_audit_from_agentrail_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agentrail summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agentrail_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "noca-discover-import":
            from .noca_discover_import import relai_audit_from_noca_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read noca summary {args.report}: {exc}") from exc
            audit = relai_audit_from_noca_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "sandbox-conformance-discover-import":
            from .sandbox_conformance_discover_import import (
                relai_audit_from_sandbox_conformance_result,
            )

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read sandbox-conformance result {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_sandbox_conformance_result(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "sandbox-conformance-compare":
            from .sandbox_conformance_compare import (
                compare_sandbox_conformance_results,
            )

            _validate_output_paths(
                args.json_out,
                None,
                None,
                {"baseline": args.baseline, "candidate": args.candidate},
            )
            from .otel import MAX_INPUT_BYTES

            inputs = {}
            for name, path in (
                ("baseline", args.baseline),
                ("candidate", args.candidate),
            ):
                try:
                    with path.open("rb") as source:
                        raw_bytes = source.read(MAX_INPUT_BYTES + 1)
                    if len(raw_bytes) > MAX_INPUT_BYTES:
                        raise InputError(
                            f"sandbox-conformance {name} result exceeds "
                            f"the {MAX_INPUT_BYTES}-byte input limit"
                        )
                    inputs[name] = json.loads(
                        raw_bytes, object_pairs_hook=reject_duplicate_keys
                    )
                except (
                    OSError,
                    UnicodeError,
                    json.JSONDecodeError,
                    DuplicateJSONKeyError,
                ) as exc:
                    raise InputError(
                        f"cannot read sandbox-conformance {name} result {path}: {exc}"
                    ) from exc
            comparison = compare_sandbox_conformance_results(
                inputs["baseline"], inputs["candidate"]
            )
            payload = json.dumps(comparison, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write sandbox-conformance comparison {args.json_out}: {reason}"
                ) from exc
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "gate_status": comparison["gate_status"],
                        "regressions": len(comparison["regressions"]),
                        "out": str(args.json_out),
                    },
                    sort_keys=True,
                )
            )
            return 0 if comparison["gate_status"] == "pass" else 1

        if args.command == "harness2-discover-import":
            from .harness2_discover_import import relai_audit_from_harness2_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read harness2 summary {args.report}: {exc}") from exc
            audit = relai_audit_from_harness2_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "shannon-discover-import":
            from .shannon_discover_import import relai_audit_from_shannon_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read shannon summary {args.report}: {exc}") from exc
            audit = relai_audit_from_shannon_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "websitebench-discover-import":
            from .websitebench_discover_import import relai_audit_from_websitebench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read websitebench summary {args.report}: {exc}") from exc
            audit = relai_audit_from_websitebench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "ifixai-discover-import":
            from .ifixai_discover_import import relai_audit_from_ifixai_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read ifixai summary {args.report}: {exc}") from exc
            audit = relai_audit_from_ifixai_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mlebench-discover-import":
            from .mlebench_discover_import import relai_audit_from_mlebench_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read mlebench summary {args.report}: {exc}") from exc
            audit = relai_audit_from_mlebench_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "verifiers-discover-import":
            from .verifiers_discover_import import relai_audit_from_verifiers_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read verifiers summary {args.report}: {exc}") from exc
            audit = relai_audit_from_verifiers_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "giskard-discover-import":
            from .giskard_discover_import import relai_audit_from_giskard_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read giskard summary {args.report}: {exc}") from exc
            audit = relai_audit_from_giskard_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agent-learning-report-import":
            from .agent_learning_report_import import audit_agent_learning_report

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read Agent Learning report {args.report}: {exc}") from exc
            audit = audit_agent_learning_report(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write Agent Learning audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "execution_complete": audit["execution_complete"],
                "case_count": audit["case_count"],
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "futureagi-trace-seed":
            from .futureagi_trace_seed import futureagi_traces_to_seed

            _validate_output_paths(args.json_out, None, None, {"traces": args.traces})
            payload = futureagi_traces_to_seed(
                args.traces,
                include_content=args.include_content,
            )
            try:
                write_atomic(
                    args.json_out,
                    json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                )
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write Future AGI trace seed {args.json_out}: {reason}"
                ) from exc
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "case_count": len(payload["cases"]),
                        "source_content_included": payload["source_content_included"],
                        "out": str(args.json_out),
                    },
                    sort_keys=True,
                )
            )
            return 0

        if args.command == "agent-learning-run-import":
            from .agent_learning_run_import import audit_agent_learning_run

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read Agent Learning run {args.report}: {exc}") from exc
            audit = audit_agent_learning_run(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write Agent Learning run audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "run_profile": audit["run_profile"],
                "run_status": audit["run_status"],
                "execution_passed": audit["execution_passed"],
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0 if not args.require_pass or audit["execution_passed"] else 1

        if args.command == "langfuse-discover-import":
            from .langfuse_discover_import import relai_audit_from_langfuse_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read langfuse summary {args.report}: {exc}") from exc
            audit = relai_audit_from_langfuse_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "opik-discover-import":
            from .opik_discover_import import relai_audit_from_opik_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read opik summary {args.report}: {exc}") from exc
            audit = relai_audit_from_opik_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "langwatch-discover-import":
            from .langwatch_discover_import import relai_audit_from_langwatch_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read langwatch summary {args.report}: {exc}") from exc
            audit = relai_audit_from_langwatch_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "phoenix-discover-import":
            from .phoenix_discover_import import relai_audit_from_phoenix_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read phoenix summary {args.report}: {exc}") from exc
            audit = relai_audit_from_phoenix_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "deepeval-discover-import":
            from .deepeval_discover_import import relai_audit_from_deepeval_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read deepeval summary {args.report}: {exc}") from exc
            audit = relai_audit_from_deepeval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "trulens-discover-import":
            from .trulens_discover_import import relai_audit_from_trulens_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read trulens summary {args.report}: {exc}") from exc
            audit = relai_audit_from_trulens_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "openlit-discover-import":
            from .openlit_discover_import import relai_audit_from_openlit_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read openlit summary {args.report}: {exc}") from exc
            audit = relai_audit_from_openlit_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mlflow-discover-import":
            from .mlflow_discover_import import relai_audit_from_mlflow_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read mlflow summary {args.report}: {exc}") from exc
            audit = relai_audit_from_mlflow_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mlflow-assessment-seed":
            from .mlflow_assessment_seed import mlflow_assessments_to_seed

            _validate_output_paths(args.json_out, None, None, {"traces": args.traces})
            payload = mlflow_assessments_to_seed(
                args.traces,
                include_source_traces=args.include_source_traces,
            )
            try:
                write_atomic(
                    args.json_out,
                    json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                )
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write assessment seed {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "cases": payload["case_count"],
                "review_items": payload["review_item_count"],
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mlflow-evaluation-import":
            from .mlflow_eval_result import mlflow_evaluation_result_audit
            from .jsonutil import JSONNestingError, check_json_nesting
            from .otel import MAX_INPUT_BYTES

            _validate_output_paths(args.json_out, None, None, {"result": args.result})
            try:
                if args.result.stat().st_size > MAX_INPUT_BYTES:
                    raise InputError(
                        f"MLflow evaluation result exceeds the {MAX_INPUT_BYTES}-byte input limit"
                    )
                text = args.result.read_text(encoding="utf-8")
                check_json_nesting(text)
                raw = json.loads(
                    text,
                    object_pairs_hook=reject_duplicate_keys,
                    parse_constant=_reject_non_json_constant,
                )
            except InputError:
                raise
            except (
                OSError,
                UnicodeError,
                json.JSONDecodeError,
                DuplicateJSONKeyError,
                JSONNestingError,
                ValueError,
                RecursionError,
            ) as exc:
                raise InputError(f"cannot read MLflow evaluation result {args.result}: {exc}") from exc
            report = mlflow_evaluation_result_audit(
                raw,
                include_values=args.include_values,
            )
            try:
                payload = json.dumps(
                    report,
                    indent=2,
                    sort_keys=True,
                    ensure_ascii=False,
                    allow_nan=False,
                ) + "\n"
                write_atomic(args.json_out, payload)
            except (OSError, ValueError) as exc:
                reason = getattr(exc, "strerror", None) or str(exc)
                raise InputError(f"cannot write MLflow evaluation audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "rows": report["row_count"],
                "assessments": len(report["assessment_summary"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mlflow-issue-diff":
            from .mlflow_issue_diff import diff_mlflow_issue_snapshots

            _validate_output_paths(
                args.json_out,
                None,
                None,
                {"baseline": args.baseline, "candidate": args.candidate},
            )
            report = diff_mlflow_issue_snapshots(
                args.baseline,
                args.candidate,
                include_text=args.include_text,
            )
            try:
                write_json(report, args.json_out)
            except (OSError, ValueError) as exc:
                reason = getattr(exc, "strerror", None) or str(exc)
                raise InputError(
                    f"cannot write MLflow issue diff {args.json_out}: {reason}"
                ) from exc
            print(
                json.dumps(
                    {"status": "ok", **report["counts"], "out": str(args.json_out)},
                    sort_keys=True,
                )
            )
            return 0

        if args.command == "laminar-discover-import":
            from .laminar_discover_import import relai_audit_from_laminar_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read laminar summary {args.report}: {exc}") from exc
            audit = relai_audit_from_laminar_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "helicone-discover-import":
            from .helicone_discover_import import relai_audit_from_helicone_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read helicone summary {args.report}: {exc}") from exc
            audit = relai_audit_from_helicone_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "autoevals-discover-import":
            from .autoevals_discover_import import relai_audit_from_autoevals_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read autoevals summary {args.report}: {exc}") from exc
            audit = relai_audit_from_autoevals_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "langsmith-discover-import":
            from .langsmith_discover_import import relai_audit_from_langsmith_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read langsmith summary {args.report}: {exc}") from exc
            audit = relai_audit_from_langsmith_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "ragas-discover-import":
            from .ragas_discover_import import relai_audit_from_ragas_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read ragas summary {args.report}: {exc}") from exc
            audit = relai_audit_from_ragas_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "jina-reader-discover-import":
            from .jina_reader_discover_import import relai_audit_from_jina_reader_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read jina reader summary {args.report}: {exc}") from exc
            audit = relai_audit_from_jina_reader_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "scrapegraph-discover-import":
            from .scrapegraph_discover_import import relai_audit_from_scrapegraph_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read scrapegraph summary {args.report}: {exc}") from exc
            audit = relai_audit_from_scrapegraph_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "stagehand-discover-import":
            from .stagehand_discover_import import relai_audit_from_stagehand_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read stagehand summary {args.report}: {exc}") from exc
            audit = relai_audit_from_stagehand_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "judgeval-discover-import":
            from .judgeval_discover_import import relai_audit_from_judgeval_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read judgeval summary {args.report}: {exc}") from exc
            audit = relai_audit_from_judgeval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "openllmetry-discover-import":
            from .openllmetry_discover_import import relai_audit_from_openllmetry_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read openllmetry summary {args.report}: {exc}") from exc
            audit = relai_audit_from_openllmetry_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "weave-discover-import":
            from .weave_discover_import import relai_audit_from_weave_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read weave summary {args.report}: {exc}") from exc
            audit = relai_audit_from_weave_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "litellm-discover-import":
            from .litellm_discover_import import relai_audit_from_litellm_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read litellm summary {args.report}: {exc}") from exc
            audit = relai_audit_from_litellm_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "garak-discover-import":
            from .garak_discover_import import relai_audit_from_garak_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read garak summary {args.report}: {exc}") from exc
            audit = relai_audit_from_garak_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "portkey-discover-import":
            from .portkey_discover_import import relai_audit_from_portkey_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read portkey summary {args.report}: {exc}") from exc
            audit = relai_audit_from_portkey_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agenta-discover-import":
            from .agenta_discover_import import relai_audit_from_agenta_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agenta summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agenta_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "evidently-discover-import":
            from .evidently_discover_import import relai_audit_from_evidently_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read evidently summary {args.report}: {exc}") from exc
            audit = relai_audit_from_evidently_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "openai-evals-discover-import":
            from .openai_evals_discover_import import relai_audit_from_openai_evals_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read openai evals summary {args.report}: {exc}") from exc
            audit = relai_audit_from_openai_evals_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "lm-eval-harness-discover-import":
            from .lm_eval_harness_discover_import import relai_audit_from_lm_eval_harness_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read lm-eval harness summary {args.report}: {exc}") from exc
            audit = relai_audit_from_lm_eval_harness_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "evalscope-discover-import":
            from .evalscope_discover_import import relai_audit_from_evalscope_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read evalscope summary {args.report}: {exc}") from exc
            audit = relai_audit_from_evalscope_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "routellm-discover-import":
            from .routellm_discover_import import relai_audit_from_routellm_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read routellm summary {args.report}: {exc}") from exc
            audit = relai_audit_from_routellm_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "ragaai-catalyst-discover-import":
            from .ragaai_catalyst_discover_import import relai_audit_from_ragaai_catalyst_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read ragaai catalyst summary {args.report}: {exc}") from exc
            audit = relai_audit_from_ragaai_catalyst_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agno-discover-import":
            from .agno_discover_import import relai_audit_from_agno_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agno summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agno_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "pydantic-ai-discover-import":
            from .pydantic_ai_discover_import import relai_audit_from_pydantic_ai_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read pydantic ai summary {args.report}: {exc}") from exc
            audit = relai_audit_from_pydantic_ai_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "smolagents-discover-import":
            from .smolagents_discover_import import relai_audit_from_smolagents_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read smolagents summary {args.report}: {exc}") from exc
            audit = relai_audit_from_smolagents_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "browserbase-discover-import":
            from .browserbase_discover_import import relai_audit_from_browserbase_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read browserbase summary {args.report}: {exc}") from exc
            audit = relai_audit_from_browserbase_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "browser-use-discover-import":
            from .browser_use_discover_import import relai_audit_from_browser_use_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read browser-use summary {args.report}: {exc}") from exc
            audit = relai_audit_from_browser_use_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "crewai-discover-import":
            from .crewai_discover_import import relai_audit_from_crewai_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read crewai summary {args.report}: {exc}") from exc
            audit = relai_audit_from_crewai_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "langchain-discover-import":
            from .langchain_discover_import import relai_audit_from_langchain_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read langchain summary {args.report}: {exc}") from exc
            audit = relai_audit_from_langchain_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "langgraph-discover-import":
            from .langgraph_discover_import import relai_audit_from_langgraph_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read langgraph summary {args.report}: {exc}") from exc
            audit = relai_audit_from_langgraph_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "autogen-discover-import":
            from .autogen_discover_import import relai_audit_from_autogen_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read autogen summary {args.report}: {exc}") from exc
            audit = relai_audit_from_autogen_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "llama-index-discover-import":
            from .llama_index_discover_import import relai_audit_from_llama_index_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read llama_index summary {args.report}: {exc}") from exc
            audit = relai_audit_from_llama_index_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "llamaparse-discover-import":
            from .llamaparse_discover_import import relai_audit_from_llamaparse_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read llamaparse summary {args.report}: {exc}") from exc
            audit = relai_audit_from_llamaparse_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "pathway-discover-import":
            from .pathway_discover_import import relai_audit_from_pathway_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read pathway summary {args.report}: {exc}") from exc
            audit = relai_audit_from_pathway_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "docling-discover-import":
            from .docling_discover_import import relai_audit_from_docling_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read docling summary {args.report}: {exc}") from exc
            audit = relai_audit_from_docling_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mineru-discover-import":
            from .mineru_discover_import import relai_audit_from_mineru_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read mineru summary {args.report}: {exc}") from exc
            audit = relai_audit_from_mineru_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "marker-discover-import":
            from .marker_discover_import import relai_audit_from_marker_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read marker summary {args.report}: {exc}") from exc
            audit = relai_audit_from_marker_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "surya-discover-import":
            from .surya_discover_import import relai_audit_from_surya_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read surya summary {args.report}: {exc}") from exc
            audit = relai_audit_from_surya_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "skyvern-discover-import":
            from .skyvern_discover_import import relai_audit_from_skyvern_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read skyvern summary {args.report}: {exc}") from exc
            audit = relai_audit_from_skyvern_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "olmocr-discover-import":
            from .olmocr_discover_import import relai_audit_from_olmocr_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read olmocr summary {args.report}: {exc}") from exc
            audit = relai_audit_from_olmocr_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "paddleocr-discover-import":
            from .paddleocr_discover_import import relai_audit_from_paddleocr_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read paddleocr summary {args.report}: {exc}") from exc
            audit = relai_audit_from_paddleocr_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "nougat-discover-import":
            from .nougat_discover_import import relai_audit_from_nougat_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read nougat summary {args.report}: {exc}") from exc
            audit = relai_audit_from_nougat_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "deepseek-ocr-discover-import":
            from .deepseek_ocr_discover_import import relai_audit_from_deepseek_ocr_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read deepseek ocr summary {args.report}: {exc}") from exc
            audit = relai_audit_from_deepseek_ocr_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "fastmcp-discover-import":
            from .fastmcp_discover_import import relai_audit_from_fastmcp_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read fastmcp summary {args.report}: {exc}") from exc
            audit = relai_audit_from_fastmcp_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "openhands-discover-import":
            from .openhands_discover_import import relai_audit_from_openhands_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read openhands summary {args.report}: {exc}") from exc
            audit = relai_audit_from_openhands_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "camel-discover-import":
            from .camel_discover_import import relai_audit_from_camel_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read camel summary {args.report}: {exc}") from exc
            audit = relai_audit_from_camel_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "a2a-discover-import":
            from .a2a_discover_import import relai_audit_from_a2a_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read a2a summary {args.report}: {exc}") from exc
            audit = relai_audit_from_a2a_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "adk-discover-import":
            from .adk_discover_import import relai_audit_from_adk_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read adk summary {args.report}: {exc}") from exc
            audit = relai_audit_from_adk_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mastra-discover-import":
            from .mastra_discover_import import relai_audit_from_mastra_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read mastra summary {args.report}: {exc}") from exc
            audit = relai_audit_from_mastra_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "rag-anything-discover-import":
            from .rag_anything_discover_import import relai_audit_from_rag_anything_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read rag-anything summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_rag_anything_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "dspy-discover-import":
            from .dspy_discover_import import relai_audit_from_dspy_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read dspy summary {args.report}: {exc}") from exc
            audit = relai_audit_from_dspy_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "instructor-discover-import":
            from .instructor_discover_import import relai_audit_from_instructor_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read instructor summary {args.report}: {exc}") from exc
            audit = relai_audit_from_instructor_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "semantic-kernel-discover-import":
            from .semantic_kernel_discover_import import relai_audit_from_semantic_kernel_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read semantic kernel summary {args.report}: {exc}") from exc
            audit = relai_audit_from_semantic_kernel_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mirascope-discover-import":
            from .mirascope_discover_import import relai_audit_from_mirascope_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read mirascope summary {args.report}: {exc}") from exc
            audit = relai_audit_from_mirascope_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "outlines-discover-import":
            from .outlines_discover_import import relai_audit_from_outlines_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read outlines summary {args.report}: {exc}") from exc
            audit = relai_audit_from_outlines_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "guardrails-discover-import":
            from .guardrails_discover_import import relai_audit_from_guardrails_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read guardrails summary {args.report}: {exc}") from exc
            audit = relai_audit_from_guardrails_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "blaxel-discover-import":
            from .blaxel_discover_import import relai_audit_from_blaxel_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read blaxel summary {args.report}: {exc}") from exc
            audit = relai_audit_from_blaxel_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "marvin-discover-import":
            from .marvin_discover_import import relai_audit_from_marvin_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read marvin summary {args.report}: {exc}") from exc
            audit = relai_audit_from_marvin_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "sglang-discover-import":
            from .sglang_discover_import import relai_audit_from_sglang_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read sglang summary {args.report}: {exc}") from exc
            audit = relai_audit_from_sglang_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "vllm-discover-import":
            from .vllm_discover_import import relai_audit_from_vllm_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read vllm summary {args.report}: {exc}") from exc
            audit = relai_audit_from_vllm_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "llama-cpp-discover-import":
            from .llama_cpp_discover_import import relai_audit_from_llama_cpp_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read llama_cpp summary {args.report}: {exc}") from exc
            audit = relai_audit_from_llama_cpp_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "ollama-discover-import":
            from .ollama_discover_import import relai_audit_from_ollama_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read ollama summary {args.report}: {exc}") from exc
            audit = relai_audit_from_ollama_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "lmdeploy-discover-import":
            from .lmdeploy_discover_import import relai_audit_from_lmdeploy_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read lmdeploy summary {args.report}: {exc}") from exc
            audit = relai_audit_from_lmdeploy_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "haystack-discover-import":
            from .haystack_discover_import import relai_audit_from_haystack_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read haystack summary {args.report}: {exc}") from exc
            audit = relai_audit_from_haystack_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "tensorrt-llm-discover-import":
            from .tensorrt_llm_discover_import import relai_audit_from_tensorrt_llm_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read tensorrt-llm summary {args.report}: {exc}") from exc
            audit = relai_audit_from_tensorrt_llm_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "deepspeed-discover-import":
            from .deepspeed_discover_import import relai_audit_from_deepspeed_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read deepspeed summary {args.report}: {exc}") from exc
            audit = relai_audit_from_deepspeed_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "unstructured-discover-import":
            from .unstructured_discover_import import relai_audit_from_unstructured_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read unstructured summary {args.report}: {exc}") from exc
            audit = relai_audit_from_unstructured_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "chroma-discover-import":
            from .chroma_discover_import import relai_audit_from_chroma_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read chroma summary {args.report}: {exc}") from exc
            audit = relai_audit_from_chroma_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "qdrant-discover-import":
            from .qdrant_discover_import import relai_audit_from_qdrant_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read qdrant summary {args.report}: {exc}") from exc
            audit = relai_audit_from_qdrant_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                raise InputError(f"cannot write qdrant discover audit {args.json_out}: {exc}") from exc
            return 0

        if args.command == "lancedb-discover-import":
            from .lancedb_discover_import import relai_audit_from_lancedb_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read lancedb summary {args.report}: {exc}") from exc
            audit = relai_audit_from_lancedb_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "weaviate-discover-import":
            from .weaviate_discover_import import relai_audit_from_weaviate_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read weaviate summary {args.report}: {exc}") from exc
            audit = relai_audit_from_weaviate_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "milvus-discover-import":
            from .milvus_discover_import import relai_audit_from_milvus_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read milvus summary {args.report}: {exc}") from exc
            audit = relai_audit_from_milvus_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "mem0-discover-import":
            from .mem0_discover_import import relai_audit_from_mem0_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read mem0 summary {args.report}: {exc}") from exc
            audit = relai_audit_from_mem0_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "zep-discover-import":
            from .zep_discover_import import relai_audit_from_zep_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read zep summary {args.report}: {exc}") from exc
            audit = relai_audit_from_zep_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "graphiti-discover-import":
            from .graphiti_discover_import import relai_audit_from_graphiti_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read graphiti summary {args.report}: {exc}") from exc
            audit = relai_audit_from_graphiti_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "graphrag-discover-import":
            from .graphrag_discover_import import relai_audit_from_graphrag_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read graphrag summary {args.report}: {exc}") from exc
            audit = relai_audit_from_graphrag_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "llm-graph-builder-discover-import":
            from .llm_graph_builder_discover_import import (
                relai_audit_from_llm_graph_builder_summary,
            )

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read llm graph builder summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_llm_graph_builder_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "lightrag-discover-import":
            from .lightrag_discover_import import relai_audit_from_lightrag_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read lightrag summary {args.report}: {exc}") from exc
            audit = relai_audit_from_lightrag_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "letta-discover-import":
            from .letta_discover_import import relai_audit_from_letta_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read letta summary {args.report}: {exc}") from exc
            audit = relai_audit_from_letta_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "crawl4ai-discover-import":
            from .crawl4ai_discover_import import relai_audit_from_crawl4ai_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read crawl4ai summary {args.report}: {exc}") from exc
            audit = relai_audit_from_crawl4ai_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "cognee-discover-import":
            from .cognee_discover_import import relai_audit_from_cognee_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read cognee summary {args.report}: {exc}") from exc
            audit = relai_audit_from_cognee_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "firecrawl-discover-import":
            from .firecrawl_discover_import import relai_audit_from_firecrawl_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read firecrawl summary {args.report}: {exc}") from exc
            audit = relai_audit_from_firecrawl_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "guidance-discover-import":
            from .guidance_discover_import import relai_audit_from_guidance_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read guidance summary {args.report}: {exc}") from exc
            audit = relai_audit_from_guidance_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "baml-discover-import":
            from .baml_discover_import import relai_audit_from_baml_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read baml summary {args.report}: {exc}") from exc
            audit = relai_audit_from_baml_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "baserun-discover-import":
            from .baserun_discover_import import relai_audit_from_baserun_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read baserun summary {args.report}: {exc}") from exc
            audit = relai_audit_from_baserun_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "beeai-discover-import":
            from .beeai_discover_import import relai_audit_from_beeai_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read beeai summary {args.report}: {exc}") from exc
            audit = relai_audit_from_beeai_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agentscope-discover-import":
            from .agentscope_discover_import import relai_audit_from_agentscope_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agentscope summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agentscope_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "atomic-agents-discover-import":
            from .atomic_agents_discover_import import relai_audit_from_atomic_agents_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read atomic agents summary {args.report}: {exc}") from exc
            audit = relai_audit_from_atomic_agents_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "swarms-discover-import":
            from .swarms_discover_import import relai_audit_from_swarms_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read swarms summary {args.report}: {exc}") from exc
            audit = relai_audit_from_swarms_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "controlflow-discover-import":
            from .controlflow_discover_import import relai_audit_from_controlflow_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read controlflow summary {args.report}: {exc}") from exc
            audit = relai_audit_from_controlflow_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agent-framework-discover-import":
            from .agent_framework_discover_import import relai_audit_from_agent_framework_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agent framework summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agent_framework_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "composio-discover-import":
            from .composio_discover_import import relai_audit_from_composio_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read composio summary {args.report}: {exc}") from exc
            audit = relai_audit_from_composio_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                raise InputError(f"cannot write composio discover audit {args.json_out}: {exc}") from exc
            return 0

        if args.command == "e2b-discover-import":
            from .e2b_discover_import import relai_audit_from_e2b_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read e2b summary {args.report}: {exc}") from exc
            audit = relai_audit_from_e2b_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "daytona-discover-import":
            from .daytona_discover_import import relai_audit_from_daytona_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read daytona summary {args.report}: {exc}") from exc
            audit = relai_audit_from_daytona_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "modal-discover-import":
            from .modal_discover_import import relai_audit_from_modal_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read modal summary {args.report}: {exc}") from exc
            audit = relai_audit_from_modal_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agentops-discover-import":
            from .agentops_discover_import import relai_audit_from_agentops_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agentops summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agentops_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "runpod-discover-import":
            from .runpod_discover_import import relai_audit_from_runpod_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read runpod summary {args.report}: {exc}") from exc
            audit = relai_audit_from_runpod_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "northflank-discover-import":
            from .northflank_discover_import import relai_audit_from_northflank_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read northflank summary {args.report}: {exc}") from exc
            audit = relai_audit_from_northflank_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "promptfoo-discover-import":
            from .promptfoo_discover_import import relai_audit_from_promptfoo_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read promptfoo summary {args.report}: {exc}") from exc
            audit = relai_audit_from_promptfoo_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agent-eval-loop-discover-import":
            from .agent_eval_loop_discover_import import relai_audit_from_agent_eval_loop_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read agent eval loop summary {args.report}: {exc}") from exc
            audit = relai_audit_from_agent_eval_loop_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write relai audit {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "agentdojo-discover-import":
            from .agentdojo_discover_import import relai_audit_from_agentdojo_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read agentdojo summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_agentdojo_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0

        if args.command == "strands-eval-discover-import":
            from .strands_eval_discover_import import relai_audit_from_strands_eval_summary

            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read strands eval summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_strands_eval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "rsi-eval-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read rsi eval summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_rsi_eval_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "harness-eval-verdict-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read harness eval verdict summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_harness_eval_verdict(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "dab-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read dab summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_dab_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "browsecomp-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read browsecomp summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_browsecomp_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "skillevaluator-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read skillevaluator summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_skillevaluator_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "cloudflare-security-audit-import":
            _validate_output_paths(
                args.json_out, None, None, {"findings": args.findings}
            )
            try:
                raw_bytes = args.findings.read_bytes()
                if len(raw_bytes) > MAX_REPORT_BYTES:
                    raise InputError(
                        f"Cloudflare security findings exceed {MAX_REPORT_BYTES} bytes"
                    )
                raw = json.loads(
                    raw_bytes.decode("utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                    parse_constant=_reject_non_json_constant,
                )
            except InputError:
                raise
            except (OSError, UnicodeError, ValueError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read Cloudflare security findings {args.findings}: {exc}"
                ) from exc
            audit = relai_audit_from_cloudflare_security_findings(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(
                json.dumps(
                    {
                        "status": "ok",
                        "gate_status": audit["gate_status"],
                        "findings": len(audit["findings"]),
                        "out": str(args.json_out),
                    },
                    sort_keys=True,
                )
            )
            return 0
        if args.command == "verdict-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read verdict summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_verdict_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "abstain-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read abstain summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_abstain_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "acg-discover-import":
            _validate_output_paths(args.json_out, None, None, {"report": args.report})
            try:
                raw = json.loads(
                    args.report.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(
                    f"cannot read acg summary {args.report}: {exc}"
                ) from exc
            audit = relai_audit_from_acg_summary(raw)
            payload = json.dumps(audit, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write relai audit {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": audit["gate_status"],
                "findings": len(audit["findings"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "evidence-ledger-baseline":
            _validate_output_paths(args.json_out, None, None, {"--inputs": args.inputs})
            inputs = load_jsonl_rows(args.inputs)
            payload = write_baseline_predictions(inputs)
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write predictions {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "cases": len(inputs),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "evidence-ledger-score":
            _validate_output_paths(
                args.json_out,
                None,
                None,
                {
                    "--inputs": args.inputs,
                    "--labels": args.labels,
                    "predictions": args.predictions,
                },
            )
            inputs = load_jsonl_rows(args.inputs)
            labels = load_jsonl_rows(args.labels)
            predictions = load_jsonl_rows(args.predictions)
            report = score_evidence_ledger_predictions(inputs, labels, predictions)
            payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
            try:
                write_atomic(args.json_out, payload)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(
                    f"cannot write score report {args.json_out}: {reason}"
                ) from exc
            print(json.dumps({
                "status": "ok",
                "gate_status": report["gate"]["status"],
                "verdict_accuracy": report["verdict_accuracy"],
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "harness-import-harbor-paired":
            _validate_output_paths(args.json_out, None, None, {"--export": args.export})
            try:
                raw = json.loads(
                    args.export.read_text(encoding="utf-8"),
                    object_pairs_hook=reject_duplicate_keys,
                )
            except (OSError, UnicodeError, json.JSONDecodeError, DuplicateJSONKeyError) as exc:
                raise InputError(f"cannot read harbor paired export {args.export}: {exc}") from exc
            harness = validate_harness_benchmark(harbor_paired_to_harness_benchmark(raw))
            try:
                write_json(harness, args.json_out)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write harness benchmark {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "tasks": len(harness["tasks"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "harness2-manifest-template":
            _validate_output_paths(
                args.json_out,
                None,
                None,
                {f"summary {index}": path for index, path in enumerate(args.summaries, 1)},
            )
            payload = harness2_manifest_template(args.summaries)
            try:
                write_json(payload, args.json_out)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write Harness² manifest template {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "template",
                "summaries": len(payload["records"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "harness-import-harness2":
            input_paths = {f"summary {index}": path for index, path in enumerate(args.summaries, 1)}
            if args.manifest is not None:
                input_paths["measurement manifest"] = args.manifest
            _validate_output_paths(
                args.json_out,
                None,
                None,
                input_paths,
            )
            summaries = (
                load_harness2_native_inputs(args.summaries, args.manifest)
                if args.manifest is not None
                else load_harness2_summaries(args.summaries)
            )
            payload = harness2_summaries_to_sequence_benchmark(
                summaries,
                benchmark_id=args.id,
                benchmark=args.benchmark,
                model=args.model,
                baseline=args.baseline,
                candidate=args.candidate,
            )
            try:
                write_json(payload, args.json_out)
            except OSError as exc:
                reason = exc.strerror or "filesystem error"
                raise InputError(f"cannot write Harness² import {args.json_out}: {reason}") from exc
            print(json.dumps({
                "status": "ok",
                "tasks": len(payload["source"]["lineage"]),
                "out": str(args.json_out),
            }, sort_keys=True))
            return 0
        if args.command == "harness-benchmark":
            _validate_output_paths(
                args.json_out, args.html_out, None,
                {"--benchmark": args.benchmark},
            )
            report = evaluate_harness_benchmark(
                load_harness_benchmark(args.benchmark),
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write JSON report {args.json_out}: {reason}") from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_harness_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write HTML report {args.html_out}: {reason}") from exc
            print(json.dumps({
                "benchmark_id": report["benchmark_id"],
                "baseline": report["baseline"],
                "candidate": report["candidate"],
                "strategies": report["strategies"],
                "paired_effects": report["paired_effects"],
            }, sort_keys=True))
            return 0
        if args.command == "branch-search-benchmark":
            _validate_output_paths(
                args.json_out,
                args.html_out,
                None,
                {"--results": args.results},
            )
            report = evaluate_gcpu_branch_results(
                load_gcpu_branch_results(args.results),
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write JSON report {args.json_out}: {reason}") from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_gcpu_branch_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write HTML report {args.html_out}: {reason}") from exc
            print(json.dumps({
                "format": report["format"],
                "task_count": report["task_count"],
                "k": report["k"],
                "pass_rates": report["pass_rates"],
                "paired_effect": report["paired_effect"],
                "selection": report["selection"],
                "resource_summary": report["resource_summary"],
            }, sort_keys=True))
            return 0
        if args.command == "harness-sequence-benchmark":
            _validate_output_paths(
                args.json_out,
                args.html_out,
                None,
                {"--benchmark": args.benchmark},
            )
            report = evaluate_sequential_harness_benchmark(
                load_sequential_harness_benchmark(args.benchmark),
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write JSON report {args.json_out}: {reason}"
                    ) from exc
            if args.html_out:
                try:
                    write_atomic(
                        args.html_out, render_sequential_harness_html(report)
                    )
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write HTML report {args.html_out}: {reason}"
                    ) from exc
            print(json.dumps({
                "benchmark_id": report["benchmark_id"],
                "counts": report["counts"],
                "overall": report["overall"],
                "guardrails": report["guardrails"],
            }, sort_keys=True))
            return 0 if report["guardrails"]["success_non_inferiority"]["status"] == "pass" else 1
        if args.command == "retrieval-benchmark":
            input_paths = {"--benchmark": args.benchmark}
            if args.results_json:
                input_paths["--results-json"] = args.results_json
            _validate_output_paths(
                args.json_out, args.html_out, None,
                input_paths,
            )
            benchmark = load_retrieval_benchmark(args.benchmark)
            retrieval_results = (
                load_retrieval_results(args.results_json, benchmark)
                if args.results_json
                else None
            )
            report = evaluate_retrieval_benchmark(
                benchmark,
                include_query_text=args.include_query_text,
                retrieval_results=retrieval_results,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write JSON report {args.json_out}: {reason}"
                    ) from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_retrieval_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write HTML report {args.html_out}: {reason}"
                    ) from exc
            print(json.dumps({
                "benchmark_id": report["benchmark_id"],
                "retriever": report["retriever"],
                "summary": report["summary"],
                "gate": report["gate"],
            }, sort_keys=True))
            return 0 if report["gate"]["status"] == "pass" else 1
        if args.command == "archive-benchmark":
            outputs = [path for path in (args.json_out, args.html_out) if path is not None]
            if args.input.is_dir():
                input_root = args.input.resolve()
                for output in outputs:
                    if output.resolve().is_relative_to(input_root):
                        raise InputError("archive benchmark reports cannot be written inside the input directory")
            _validate_output_paths(
                args.json_out, args.html_out, None, {"--input": args.input}
            )
            report = evaluate_archive_benchmark(
                args.input,
                include_ilogs=args.include_ilogs,
                ilogs_coder=args.ilogs_coder,
                model_bytes=args.model_bytes,
                model_share_count=args.model_share_count,
                ilogs_device=args.ilogs_device,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write JSON report {args.json_out}: {reason}") from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_archive_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write HTML report {args.html_out}: {reason}") from exc
            print(json.dumps({
                "status": report["status"],
                "input": report["input"],
                "smallest_total_storage_codec": report["smallest_total_storage_codec"],
                "results": report["results"],
                "model_assumption": report["model_assumption"],
            }, sort_keys=True))
            return 0 if report["status"] == "pass" else 1
        if args.command == "hindsight-session-report":
            inputs = {f"session export {index}": path for index, path in enumerate(args.sessions, 1)}
            _validate_output_paths(args.json_out, args.html_out, None, inputs)
            report = evaluate_hindsight_sessions(
                args.sessions, bootstrap_draws=args.bootstrap, seed=args.seed
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write JSON report {args.json_out}: {reason}") from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_hindsight_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write HTML report {args.html_out}: {reason}") from exc
            print(json.dumps({
                "sessions": report["sessions"],
                "summary": report["summary"],
                "session_cluster_bootstrap": report["session_cluster_bootstrap"],
                "outcome_counts": report["outcome_counts"],
            }, sort_keys=True))
            return 0
        if args.command == "hindsight-benchmark-report":
            inputs = {"Hindsight benchmark results": args.results}
            _validate_output_paths(args.json_out, args.html_out, None, inputs)
            report = evaluate_hindsight_benchmark(args.results)
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write JSON report {args.json_out}: {reason}") from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_hindsight_benchmark_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write HTML report {args.html_out}: {reason}") from exc
            print(json.dumps({
                "models": report["models"],
                "operation_names": report["operation_names"],
            }, sort_keys=True))
            return 0
        if args.command == "freehand-session-report":
            inputs = {
                "FreeHand metadata": args.session / ".state" / "meta.json",
                "FreeHand journal": args.session / "log" / "journal.jsonl",
            }
            _validate_output_paths(args.json_out, args.html_out, None, inputs)
            report = evaluate_freehand_session(
                args.session,
                max_input_tokens=args.max_input_tokens,
                max_output_tokens=args.max_output_tokens,
                max_cost_usd=args.max_cost_usd,
                max_elapsed_seconds=args.max_elapsed_seconds,
                max_tool_calls=args.max_tool_calls,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write JSON report {args.json_out}: {reason}"
                    ) from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_freehand_session_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(
                        f"cannot write HTML report {args.html_out}: {reason}"
                    ) from exc
            print(
                json.dumps(
                    {
                        "status": report["status"],
                        "gate_status": report["gate_status"],
                        "budget_checks": report["budget_checks"],
                        "warnings": report["warnings"],
                    },
                    sort_keys=True,
                )
            )
            return 0 if report["gate_status"] in {"not_requested", "pass"} else 1
        if args.command == "context-mode-report":
            inputs = {"baseline benchmark": args.baseline}
            if args.candidate:
                inputs["candidate benchmark"] = args.candidate
            _validate_output_paths(args.json_out, args.html_out, None, inputs)
            report = evaluate_context_mode_report(
                args.baseline,
                args.candidate,
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            if args.json_out:
                try:
                    write_json(report, args.json_out)
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write JSON report {args.json_out}: {reason}") from exc
            if args.html_out:
                try:
                    write_atomic(args.html_out, render_context_mode_html(report))
                except OSError as exc:
                    reason = exc.strerror or "filesystem error"
                    raise InputError(f"cannot write HTML report {args.html_out}: {reason}") from exc
            print(json.dumps({
                "case_count": report["summary"]["case_count"],
                "successful_case_count": report["summary"]["successful_case_count"],
                "byte_comparison_case_count": report["summary"]["byte_comparison_case_count"],
                "negative_saving_case_count": report["summary"]["negative_saving_case_count"],
                "group_count": len(report["summary"]["byte_saving_by_group"]),
                "comparison": None if "comparison" not in report else {
                    "matched_cases": report["comparison"]["matched_cases"],
                    "incompatible_shared_case_count": report["comparison"]["incompatible_shared_case_count"],
                    "timing_comparable_environment": report["comparison"]["timing_comparable_environment"],
                    "bootstrap_draws": report["comparison"].get("bootstrap", {}).get("draws"),
                },
            }, sort_keys=True))
            return 0
        if args.command == "diff-reports":
            _validate_output_paths(
                args.json_out,
                args.html_out,
                args.junit_out,
                {"baseline score report": args.baseline, "candidate score report": args.candidate},
            )
            report = diff_score_reports(
                load_score_report(args.baseline),
                load_score_report(args.candidate),
                bootstrap_draws=args.bootstrap,
                seed=args.seed,
            )
            _emit(report, args.json_out, args.html_out, args.junit_out)
            return 0 if report["summary"]["status"] == "pass" else 1
        inputs = {"--suite": args.suite}
        if args.command == "score":
            inputs["--traces"] = args.traces
        else:
            inputs["--baseline"] = args.baseline
            inputs["--candidate"] = args.candidate
        _validate_output_paths(args.json_out, args.html_out, args.junit_out, inputs)
        suite = load_suite(args.suite)
        if args.command == "score":
            report = evaluate_file(args.suite, args.traces, tuple(args.redact_key))
        else:
            redaction_keys = tuple(args.redact_key)
            baseline = evaluate_file(args.suite, args.baseline, redaction_keys)
            candidate = evaluate_file(args.suite, args.candidate, redaction_keys)
            report = compare(suite, baseline, candidate)
        _emit(report, args.json_out, args.html_out, args.junit_out)
        return 0 if report["summary"]["status"] == "pass" else 1
    except TraceBenchError as exc:
        print(f"tracebench: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
