# Harness² refinement (discover)

Trend slice for [google-research/harness2](https://github.com/google-research/harness2) propose–probe–compose distill → portable `harness2.refinement_rollup/v1` → TraceBench **`harness2-discover-import`** → **`discover-ship-gate`**.

Complements `harness-import-harness2` (sequence benchmarks). No Harness² executor or live benchmarks in TraceBench CI.

Pinned hold sketch: [`examples/harness2/hold-sketch.json`](../examples/harness2/hold-sketch.json). Hub compose: [`HARNESS2_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/HARNESS2_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench harness2-discover-import \
  examples/harness2/hold-sketch.json --json-out /tmp/h2-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/h2-discover.json
```