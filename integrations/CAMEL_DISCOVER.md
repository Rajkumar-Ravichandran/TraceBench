# CAMEL discover import

Trend slice for [camel-ai/camel](https://github.com/camel-ai/camel) multi-agent communication framework → portable `camel.role_rollup/v1` → TraceBench **`camel-discover-import`** → **`discover-ship-gate`**.

Each **society role** row needs full turn budget, tool-call validation budget, and turn ceiling on the pinned **society_id + coordinator_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench camel-discover-import \
  examples/camel/hold-sketch.json --json-out /tmp/camel-discover.json
```

Pinned hold: `examples/camel/hold-sketch.json`. Hub: `CAMEL_DISCOVER_COMPOSE.md`.