# Agentrail readiness (discover)

Trend slice for [agentrail-co/agentrail](https://github.com/agentrail-co/agentrail) `agentrail check` readiness distill → portable `agentrail.readiness_rollup/v1` → TraceBench **`agentrail-discover-import`** → **`discover-ship-gate`**.

No `agentrail-cli` HTTP scans or passive SDK traffic in TraceBench CI — frozen rollup JSON only.

Pinned hold sketch: [`examples/agentrail/hold-sketch.json`](../examples/agentrail/hold-sketch.json). Hub compose: [`AGENTRAIL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AGENTRAIL_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench agentrail-discover-import \
  examples/agentrail/hold-sketch.json --json-out /tmp/ar-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/ar-discover.json
```