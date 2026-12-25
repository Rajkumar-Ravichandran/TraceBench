# ScrapeGraphAI graph-node discover (trend)

Trend slice for [ScrapeGraphAI/Scrapegraph-ai](https://github.com/ScrapeGraphAI/Scrapegraph-ai) LLM-guided web scraping graphs → portable `scrapegraph.node_rollup/v1` → TraceBench **`scrapegraph-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench scrapegraph-discover-import \
  examples/scrapegraph/hold-sketch.json --json-out /tmp/scrapegraph-discover.json
```

Pinned hold: `examples/scrapegraph/hold-sketch.json`. Hub: [SCRAPEGRAPH_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SCRAPEGRAPH_DISCOVER_COMPOSE.md).