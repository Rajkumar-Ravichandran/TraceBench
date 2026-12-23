# Opik discover import

Trend slice for [comet-ml/opik](https://github.com/comet-ml/opik) dataset experiments → portable `opik.experiment_rollup/v1` → TraceBench **`opik-discover-import`** → **`discover-ship-gate`**.

Twist: **experiment metric coverage** — each configured Opik eval metric must score every dataset item and meet `min_pass_rate_milli`; complements `langfuse-discover-import` trace scores and offline harness rollups without calling Opik in CI.

```bash
PYTHONPATH=src python -m tracebench opik-discover-import \
  examples/opik/hold-sketch.json --json-out /tmp/opik-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/opik-discover.json
```

Hub compose (parity builder): agent-evals-lab [`OPIK_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/OPIK_DISCOVER_COMPOSE.md) (`compose_opik_discover_stack.py`).