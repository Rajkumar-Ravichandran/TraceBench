# NVIDIA NOCA task eval (discover)

Trend slice for [NVIDIA/NOCA](https://github.com/NVIDIA/NOCA) evidence-grounded task rollup → portable `noca.task_eval_rollup/v1` → TraceBench **`noca-discover-import`** → **`discover-ship-gate`**.

Complements [NOCA.md](NOCA.md) (`noca-import` → ATIF scoring). No OpenShell sandboxes, VMs, or live `noca` CLI in TraceBench CI.

Pinned hold sketch: [`examples/noca/hold-sketch.json`](../examples/noca/hold-sketch.json). Hub compose: [`NOCA_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/NOCA_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench noca-discover-import \
  examples/noca/hold-sketch.json --json-out /tmp/noca-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/noca-discover.json
```