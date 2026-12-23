# ClawBench browser-task rollups (discover)

Trend slice for [TIGER-AI-Lab/ClawBench](https://github.com/TIGER-AI-Lab/ClawBench) everyday live-site browser tasks → portable `clawbench.task_eval_rollup/v1` → TraceBench **`clawbench-discover-import`** → **`discover-ship-gate`**.

Orthogonal to [CLAW_EVAL.md](CLAW_EVAL.md) (Pass^3 harness stats) and [CLAWPROBENCH_DISCOVER.md](CLAWPROBENCH_DISCOVER.md) (OpenClaw scenario dimensions). No Docker browsers or `clawbench-eval` runs in TraceBench CI.

Pinned hold sketch: [`examples/clawbench/hold-sketch.json`](../examples/clawbench/hold-sketch.json). Hub compose: [`CLAWBENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/CLAWBENCH_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench clawbench-discover-import \
  examples/clawbench/hold-sketch.json --json-out /tmp/cb-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/cb-discover.json
```

Pairs with [WEBSITE_BENCH.md](WEBSITE_BENCH.md) and [HARBOR_RUN_DISCOVER.md](HARBOR_RUN_DISCOVER.md).