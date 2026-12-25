# Daytona discover import

Trend slice for [daytonaio/daytona](https://github.com/daytonaio/daytona) (dev workspaces / sandboxes for AI agents) → portable `daytona.workspace_rollup/v1` → TraceBench **`daytona-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench daytona-discover-import \
  examples/daytona/hold-sketch.json --json-out /tmp/daytona-discover.json
```

Pinned hold: `examples/daytona/hold-sketch.json`. Hub: `DAYTONA_DISCOVER_COMPOSE.md`.