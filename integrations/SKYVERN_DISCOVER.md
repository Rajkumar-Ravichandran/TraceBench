# Skyvern discover import

Trend slice for [Skyvern-AI/skyvern](https://github.com/Skyvern-AI/skyvern) browser automation agents for workflows → portable `skyvern.workflow_rollup/v1` → TraceBench **`skyvern-discover-import`** → **`discover-ship-gate`**.

Each **workflow step** row needs step success rate at or above budget, captcha/block events within budget, and the full workflow run must stay under **workflow_duration_ceiling_ms**.

```bash
PYTHONPATH=src python -m tracebench skyvern-discover-import \
  examples/skyvern/hold-sketch.json --json-out /tmp/skyvern-discover.json
```

Pinned hold: `examples/skyvern/hold-sketch.json`. Hub: [`SKYVERN_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SKYVERN_DISCOVER_COMPOSE.md).