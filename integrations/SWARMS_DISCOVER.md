# Swarms discover import

Trend slice for [kyegomez/swarms](https://github.com/kyegomez/swarms) multi-agent swarm orchestration → portable `swarms.swarm_rollup/v1` → TraceBench **`swarms-discover-import`** → **`discover-ship-gate`**.

Each **swarm member** row needs full `duties_fulfilled` budget, collaboration edge budget, and swarm duty ceiling on the pinned **swarm_id + topology_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench swarms-discover-import \
  examples/swarms/hold-sketch.json --json-out /tmp/swarms-discover.json
```

Pinned hold: `examples/swarms/hold-sketch.json`. Hub: `SWARMS_DISCOVER_COMPOSE.md`.