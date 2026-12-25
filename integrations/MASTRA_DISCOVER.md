# Mastra discover import

Trend slice for [mastra-ai/mastra](https://github.com/mastra-ai/mastra) TypeScript agent workflow framework → portable `mastra.workflow_rollup/v1` → TraceBench **`mastra-discover-import`** → **`discover-ship-gate`**.

Each **workflow step** row needs full step budget, branch-check budget, and workflow step ceiling on the pinned **workflow_id + runtime_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench mastra-discover-import \
  examples/mastra/hold-sketch.json --json-out /tmp/mastra-discover.json
```

Pinned hold: `examples/mastra/hold-sketch.json`. Hub: `MASTRA_DISCOVER_COMPOSE.md`.