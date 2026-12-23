# PinchBench discover import

[pinchbench/skill](https://github.com/pinchbench/skill) benchmarks OpenClaw agents on real task suites and uploads graded `results` JSON. TraceBench does **not** run live OpenClaw in CI; it imports a **portable task rollup** (`pinchbench.run_report/v1`, `schema_version` 1) from offline exports.

```bash
tracebench pinchbench-discover-import examples/pinchbench/hold-sketch.json \
  --json-out /tmp/pinchbench-discover.json
tracebench discover-ship-gate /tmp/pinchbench-discover.json
```

**Twist:** discover **hold** on sub-threshold PinchBench task scores before promoting OpenClaw model routing — complementary to [CLAWPROBENCH_DISCOVER.md](CLAWPROBENCH_DISCOVER.md) scenario dimensions and [CLAW_EVAL.md](CLAW_EVAL.md) Pass^3 stats.

Sketch: [`examples/pinchbench/hold-sketch.json`](../examples/pinchbench/hold-sketch.json). Hub compose: [`PINCHBENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/PINCHBENCH_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.