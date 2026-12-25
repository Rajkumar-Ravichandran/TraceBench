# Microsoft Agent Framework discover import

Trend slice for [microsoft/agent-framework](https://github.com/microsoft/agent-framework) (Microsoft Agent Framework) → portable `agent_framework.plugin_rollup/v1` → TraceBench **`agent-framework-discover-import`** → **`discover-ship-gate`**.

Each **framework plugin** row needs full `plugins_loaded` budget, lifecycle `hooks_fired` satisfaction, and session plugin ceiling on the pinned **session_id + host_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench agent-framework-discover-import \
  examples/agent-framework/hold-sketch.json --json-out /tmp/agent-framework-discover.json
```

Pinned hold: `examples/agent-framework/hold-sketch.json`. Hub: `AGENT_FRAMEWORK_DISCOVER_COMPOSE.md`.