# Atomic Agents discover import

Trend slice for [BrainInc/atomic-agents](https://github.com/BrainInc/atomic-agents) composable atomic agent capabilities → portable `atomic_agents.capability_rollup/v1` → TraceBench **`atomic-agents-discover-import`** → **`discover-ship-gate`**.

Each **capability slot** row needs full `slots_bound` budget, prompt token budget, and capability token ceiling on the pinned **agent_id + capability_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench atomic-agents-discover-import \
  examples/atomic-agents/hold-sketch.json --json-out /tmp/atomic-agents-discover.json
```

Pinned hold: `examples/atomic-agents/hold-sketch.json`. Hub: `ATOMIC_AGENTS_DISCOVER_COMPOSE.md`.