# Google ADK discover import

Trend slice for [google/adk-python](https://github.com/google/adk-python) Agent Development Kit → portable `adk.tool_rollup/v1` → TraceBench **`adk-discover-import`** → **`discover-ship-gate`**.

Each **tool** row in a session needs full call budget, args-field validation budget, and session call ceiling on the pinned **session_id + agent_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench adk-discover-import \
  examples/adk/hold-sketch.json --json-out /tmp/adk-discover.json
```

Pinned hold: `examples/adk/hold-sketch.json`. Hub: `ADK_DISCOVER_COMPOSE.md`.