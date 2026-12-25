# Firecrawl discover import

Trend slice for [mendableai/firecrawl](https://github.com/mendableai/firecrawl) web crawl/scrape for agents and RAG → portable `firecrawl.crawl_rollup/v1` → TraceBench **`firecrawl-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench firecrawl-discover-import \
  examples/firecrawl/hold-sketch.json --json-out /tmp/firecrawl-discover.json
```

Pinned hold: `examples/firecrawl/hold-sketch.json`. Hub: [FIRECRAWL_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/FIRECRAWL_DISCOVER_COMPOSE.md).