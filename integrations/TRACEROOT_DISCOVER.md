# TraceRoot offline eval rollups (discover)

Trend slice for [traceroot-ai/traceroot](https://github.com/traceroot-ai/traceroot) `evaluate()` run distill → portable `traceroot.eval_run_rollup/v1` → TraceBench **`traceroot-discover-import`** → **`discover-ship-gate`**.

No TraceRoot Cloud upload, detector sandboxes, or signal clustering in TraceBench CI — offline eval-run rollup JSON only.

Pinned hold sketch: [`examples/traceroot/hold-sketch.json`](../examples/traceroot/hold-sketch.json). Hub compose: [`TRACEROOT_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/TRACEROOT_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench traceroot-discover-import \
  examples/traceroot/hold-sketch.json --json-out /tmp/tr-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/tr-discover.json
```

Pairs with [PANDAPROBE_DISCOVER.md](PANDAPROBE_DISCOVER.md) (trace-level eval) and Braintrust-style harness discover imports.