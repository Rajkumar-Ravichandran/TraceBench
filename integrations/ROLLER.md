# Valen-Team Roller (trend note)

[Valen-Team/Roller](https://github.com/Valen-Team/Roller) (~100★, rising fast Dec 2025) collects agent trajectories in Docker harnesses (Codex, Claude Code, OpenClaw, …), grades benchmark samples, and exports SFT/ATIF. `roller bench report RUN_DIR --format json` emits `bench-report.json` aggregates.

## Portfolio twist: paired harness stats without SFT in CI

TraceBench does **not** run Roller containers or import `sft.jsonl` in CI. For **discover ship** gates on unscored bench samples, use portable `roller.bench_report/v1` rollups: [`ROLLER_BENCH_DISCOVER.md`](ROLLER_BENCH_DISCOVER.md) (`roller-bench-discover-import`). For **paired harness A/B** stats it reuses the **Harbor paired trial** bridge: map each Roller task’s repeated samples (`RUNS_PER_TASK` / QwenClawBench replicates) into `success`, `cost_usd`, and `duration_seconds` per harness, then compare with `harness-benchmark` (bootstrap + optional Pass^3 when ≥3 trials/task).

```bash
# Offline sketch (shape only — build the JSON from your run's sample info.json + scores)
tracebench harness-import-harbor-paired examples/roller/wildclaw-paired-sketch.json \
  --json-out /tmp/roller-harness.json
tracebench harness-benchmark /tmp/roller-harness.json --json-out /tmp/roller-report.json
```

| Roller | TraceBench |
|--------|------------|
| `roller collect --bench` graded samples | Manual/portable paired export JSON |
| `bench-report.json` model tables | `harness-benchmark` paired bootstrap effects |
| SFT / HF dataset export | Out of scope for regression gates |
| ATIF / Harbor trajectories | Complements WebsiteBench harbor import doc |

**Build the export:** For each task id, each sample directory contributes one `replicate_id`. Read graded success from the bench verifier outcome, cost from run usage fields, duration from sample timing. Keep baseline/candidate as the two harness names you compared (e.g. `codex` vs `openclaw` on the same task list).

Session friction from local coding agents layers with [AGENT_CROP.md](AGENT_CROP.md) and [AGENT_TRACE.md](AGENT_TRACE.md). Context retention stays on `context-benchmark`.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.