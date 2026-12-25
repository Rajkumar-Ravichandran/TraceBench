# Graphiti discover import

Trend slice for [getzep/graphiti](https://github.com/getzep/graphiti) temporal knowledge graph for agents → portable `graphiti.episode_rollup/v1` → TraceBench **`graphiti-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench graphiti-discover-import \
  examples/graphiti/hold-sketch.json --json-out /tmp/graphiti-discover.json
```

Pinned hold: `examples/graphiti/hold-sketch.json`. Hub: [GRAPHITI_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/GRAPHITI_DISCOVER_COMPOSE.md).