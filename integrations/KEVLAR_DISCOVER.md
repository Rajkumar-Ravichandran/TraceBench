# Kevlar discover (OWASP ASI AIVSS)

Trend slice for [toxy4ny/kevlar-benchmark](https://github.com/toxy4ny/kevlar-benchmark): distilled **AIVSS** vulnerability findings → portable `kevlar.aivss_report/v1` → TraceBench **`kevlar-discover-import`** → **`discover-ship-gate`**.

Pinned hold sketch: [`examples/kevlar/hold-sketch.json`](../examples/kevlar/hold-sketch.json). Hub compose: [`KEVLAR_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/KEVLAR_DISCOVER_COMPOSE.md) (`compose_kevlar_discover_stack.py`).

```bash
PYTHONPATH=src python -m tracebench kevlar-discover-import \
  examples/kevlar/hold-sketch.json --json-out /tmp/kevlar-discover.json
```