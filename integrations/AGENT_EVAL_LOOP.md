# RELAI agent-eval-loop (trend note)

[relai-ai/agent-eval-loop](https://github.com/relai-ai/agent-eval-loop) (~400+ stars, fast-rising Dec 2025) builds **frozen** coding-agent evals from traces, PR history, and review standards. Discovery runs inside Harbor containers; grading can include merge-ready and trust metrics.

## Portfolio twist: discover vs pinned regression

| Layer | Tool | What it proves |
|-------|------|----------------|
| Trace → eval discovery | agent-eval-loop `discover` skills | Where agents fail in real workflows; wiki of risks |
| Pinned tool-output gates | TraceBench `context-benchmark` | Evidence recall and forbidden-text retention on saved tool dumps |
| Session evidence | agent-strace + `context-pr-evidence` | What ran in the coding session vs deterministic regression |

TraceBench does **not** replace Harbor evals. It supplies **redacted, deterministic audit bundles** so RELAI discover can cite concrete compression/retention failures without pasting raw traces.

## Export a RELAI discover bundle

After you have a context benchmark JSON (from KGA `export_tracebench_context.py` or hand-authored fixtures):

```bash
python -m pip install -e .
tracebench context-relai-export examples/kga-sql-context-smoke.json \
  --json-out /tmp/kga-sql-relai-audit.json
```

The JSON includes:

- `findings[]` with `excerpts[].redacted_text` (short, claim-bearing)
- `priority_shortlist` for discover triage
- `gate_status` from the same deterministic gates as CI

Feed the file to the plugin’s discover / trace-ingest workflow, or attach it as evidence when drafting a frozen eval scenario.

## Suggested loop

1. **Discover** with agent-eval-loop on merged PRs or OTLP exports.
2. **Freeze** a scenario that reproduces the failure mode.
3. **Pin** a TraceBench context benchmark that encodes required evidence and forbidden leakage.
4. **Gate CI** with `context-benchmark`, `context-pr-evidence`, and optionally [Promptfoo](PROMPTFOO.md).
5. **Harness failures** — Terminal-Bench / Harbor via [TERMINAL_BENCH_COMPOSE.md](TERMINAL_BENCH_COMPOSE.md) (`harbor-run-discover-import`, `rsi-eval-discover-import`); enterprise SQL via [DAB_DISCOVER.md](DAB_DISCOVER.md); fixed-corpus deep research via [BROWSECOMP_DISCOVER.md](BROWSECOMP_DISCOVER.md) (`browsecomp-discover-import` after offline `evaluate_run.py` aggregation).

Portable import sketches (CI mirror): [examples/portable-discover/README.md](../examples/portable-discover/README.md). Summarize comparison rollup: [AGENT_EVAL_LOOP_DISCOVER.md](AGENT_EVAL_LOOP_DISCOVER.md) (`agent-eval-loop-discover-import`). Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Composes with [AGENT_TRACE.md](AGENT_TRACE.md) and [KGA_TOOL_OUTPUT.md](KGA_TOOL_OUTPUT.md).