# Bee Agent Framework discover import

Trend slice for [i-am-bee/beeai-framework](https://github.com/i-am-bee/beeai-framework) IBM Bee multi-agent swarms → portable `beeai.agent_rollup/v1` → TraceBench **`beeai-discover-import`** → **`discover-ship-gate`**.

Each **agent role** row needs full task budget, handoff budget, and swarm task ceiling on the pinned **swarm_id + runtime_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench beeai-discover-import \
  examples/beeai/hold-sketch.json --json-out /tmp/beeai-discover.json
```

Pinned hold: `examples/beeai/hold-sketch.json`. Hub: `BEEAI_DISCOVER_COMPOSE.md`.