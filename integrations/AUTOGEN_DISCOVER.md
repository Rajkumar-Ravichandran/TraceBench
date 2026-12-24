# AutoGen discover import

Trend slice for [microsoft/autogen](https://github.com/microsoft/autogen) multi-agent group chats → portable `autogen.agent_chat_rollup/v1` → TraceBench **`autogen-discover-import`** → **`discover-ship-gate`**.

Each **agent-turn** row needs full turn budget, zero tool-fail spike, and handoff ceiling on the pinned **team_id + chat_pattern + orchestrator**.

```bash
PYTHONPATH=src python -m tracebench autogen-discover-import \
  examples/autogen/hold-sketch.json --json-out /tmp/autogen-discover.json
```

Pinned hold: `examples/autogen/hold-sketch.json`. Hub: `AUTOGEN_DISCOVER_COMPOSE.md`.