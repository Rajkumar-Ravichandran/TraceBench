# Giskard v3 Checks discover import

Trend slice for [Giskard-AI/giskard-oss](https://github.com/Giskard-AI/giskard-oss) v3 Checks suites → portable `giskard.checks_suite_rollup/v1` → TraceBench **`giskard-discover-import`** → **`discover-ship-gate`**.

Twist: **full scenario check coverage** — each multi-turn scenario must execute and pass every check in the suite; a single `Groundedness` win does not clear discover-ship (complements `skillevaluator-discover-import` static tier-1 gates).

```bash
PYTHONPATH=src python -m tracebench giskard-discover-import \
  examples/giskard/hold-sketch.json --json-out /tmp/giskard-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/giskard-discover.json
```

Hub compose: agent-evals-lab [`GISKARD_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/GISKARD_DISCOVER_COMPOSE.md) (`compose_giskard_discover_stack.py`).