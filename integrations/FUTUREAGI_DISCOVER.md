# Future AGI discover import

Trend slice for [future-agi/future-agi](https://github.com/future-agi/future-agi) Simulate loop → portable `futureagi.sim_rollup/v1` → TraceBench **`futureagi-discover-import`** → **`discover-ship-gate`**.

Twist: **goal-by-goal simulation fulfillment** — each persona scenario must grade and pass every configured goal; complements `evalview-discover-import` golden diffs and `giskard-discover-import` offline Checks suites.

```bash
PYTHONPATH=src python -m tracebench futureagi-discover-import \
  examples/futureagi/hold-sketch.json --json-out /tmp/futureagi-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/futureagi-discover.json
```

Hub compose: agent-evals-lab [`FUTUREAGI_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/FUTUREAGI_DISCOVER_COMPOSE.md) (`compose_futureagi_discover_stack.py`).