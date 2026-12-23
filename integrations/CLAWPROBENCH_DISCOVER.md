# ClawProBench discover import

[suyoumo/ClawProBench](https://github.com/suyoumo/ClawProBench) grades OpenClaw-native scenarios with deterministic checks and writes `result_*.json` reports. TraceBench does **not** run live OpenClaw in CI; it imports a **portable scenario rollup** (`clawpro.benchmark_report/v1`, `schema_version` 1) from graded replay or live exports.

```bash
tracebench clawprobench-discover-import examples/clawprobench/hold-sketch.json \
  --json-out /tmp/clawprobench-discover.json
tracebench discover-ship-gate /tmp/clawprobench-discover.json
```

**Twist:** discover **hold** on sub-threshold scenario scores across ClawProBench dimensions before promoting OpenClaw profile changes — orthogonal to [CLAW_EVAL.md](CLAW_EVAL.md) Pass^3 harness stats, live [ClawBench](https://github.com/TIGER-AI-Lab/ClawBench) task rollups ([`CLAWBENCH_DISCOVER.md`](CLAWBENCH_DISCOVER.md)), and WebsiteBench Harbor paired imports.

Sketch: [`examples/clawprobench/hold-sketch.json`](../examples/clawprobench/hold-sketch.json). Hub compose: [`CLAWPROBENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/CLAWPROBENCH_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.