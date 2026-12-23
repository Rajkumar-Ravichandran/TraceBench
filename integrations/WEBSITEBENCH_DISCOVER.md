# WebsiteBench discover import

Trend slice for [TIGER-AI-Lab/WebsiteBench](https://github.com/TIGER-AI-Lab/WebsiteBench) Harbor rebuild tasks → portable `websitebench.rebuild_rollup/v1` → TraceBench **`websitebench-discover-import`** → **`discover-ship-gate`**.

Paired harness A/B stats remain on [`WEBSITE_BENCH.md`](WEBSITE_BENCH.md) (`harness-import-harbor-paired`). Single-run hidden-case gaps use this discover path.

```bash
PYTHONPATH=src python -m tracebench websitebench-discover-import \
  examples/websitebench/hold-sketch.json --json-out /tmp/websitebench-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/websitebench-discover.json
```

Hub compose: [`WEBSITEBENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/WEBSITEBENCH_DISCOVER_COMPOSE.md).