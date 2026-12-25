# Browserbase discover import

Trend slice for [browserbase/mcp](https://github.com/browserbase/mcp) / [browserbase/sdk](https://github.com/browserbase/sdk) hosted browser infrastructure for agents → portable `browserbase.session_rollup/v1` → TraceBench **`browserbase-discover-import`** → **`discover-ship-gate`**.

Each **session** row needs connect latency within budget, page load within budget, and concurrent tabs at or below the tab ceiling.

```bash
PYTHONPATH=src python -m tracebench browserbase-discover-import \
  examples/browserbase/hold-sketch.json --json-out /tmp/browserbase-discover.json
```

Pinned hold: `examples/browserbase/hold-sketch.json`. Hub: [`BROWSERBASE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/BROWSERBASE_DISCOVER_COMPOSE.md).