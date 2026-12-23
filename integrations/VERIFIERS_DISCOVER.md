# Prime Verifiers discover import

Trend slice for [PrimeIntellect-ai/verifiers](https://github.com/PrimeIntellect-ai/verifiers) RL/eval environments → portable `verifiers.rollout_rollup/v1` → TraceBench **`verifiers-discover-import`** → **`discover-ship-gate`**.

Twist: **`plan_rollouts` fulfillment** — each task occurrence must collect `num_rollouts` episodes with `ok=true`; a single lucky episode does not clear discover-ship (complements NeMo Gym `nemogym-discover-import` repeat/confidence gaps).

```bash
PYTHONPATH=src python -m tracebench verifiers-discover-import \
  examples/verifiers/hold-sketch.json --json-out /tmp/verifiers-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/verifiers-discover.json
```

Hub compose: agent-evals-lab [`VERIFIERS_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/VERIFIERS_DISCOVER_COMPOSE.md) (`compose_verifiers_discover_stack.py`).