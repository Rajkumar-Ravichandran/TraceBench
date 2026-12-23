# WebsiteBench (trend note)

[TIGER-AI-Lab/WebsiteBench](https://github.com/TIGER-AI-Lab/WebsiteBench) (~1.1k stars, fast-rising on the agent-evaluation topic) scores browser agents that **rebuild production sites** inside Harbor + Docker with tens of thousands of hidden UI tests.

## Portfolio twist: Harbor trials → offline paired stats

WebsiteBench needs containers, models, and `harbor run`. TraceBench does not replay browser tasks. It **imports paired trial metrics** (success, `cost_usd`, `duration_seconds`) and runs **deterministic bootstrap** comparisons via `harness-benchmark`, the same machinery used for coding-agent harness A/B tests.

| WebsiteBench / Harbor | TraceBench |
|-----------------------|------------|
| Task pass rate on hidden tests | `success` boolean per trial (author maps from Harbor report) |
| Dollars and wall time per run | `cost_usd`, `duration_seconds` |
| Leaderboard across models | Paired bootstrap on baseline vs candidate harness |

No API keys inside TraceBench. You export Harbor results to the portable JSON shape documented below.

## Workflow

1. Run WebsiteBench (or any Harbor dataset) and collect paired trials for two harness configs.
2. Write `examples/harbor/websitebench-paired-sketch.json` (schema) or your own export.
3. Convert and analyze:

```bash
python -m pip install -e .
tracebench harness-import-harbor-paired examples/harbor/websitebench-paired-sketch.json \
  --json-out /tmp/harness.json
tracebench harness-benchmark /tmp/harness.json --json-out /tmp/harness-report.json
```

4. Keep **context retention** gates on tool/output benchmarks (`context-benchmark`) separate from harness success rates.
5. For WebsiteBench hidden-case rollups (Request/Browser/System gaps), use [WEBSITEBENCH_DISCOVER.md](WEBSITEBENCH_DISCOVER.md) (`websitebench-discover-import`). Generic Harbor runs: [HARBOR_RUN_DISCOVER.md](HARBOR_RUN_DISCOVER.md).

## Portable export shape

Fields: `benchmark_id`, `benchmark`, `model`, `baseline`, `candidate`, and `tasks[]` with `trials[]` containing `baseline` / `candidate` measure objects (`success`, `cost_usd`, `duration_seconds`). See the sketch fixture in `examples/harbor/`.

Ledger: `github-portfolio/TREND_LEDGER.jsonl`. Composes with [AGENT_EVAL_LOOP.md](AGENT_EVAL_LOOP.md) (discover → freeze → pin).