# AgentScope discover import

Trend slice for [modelscope/agentscope](https://github.com/modelscope/agentscope) multi-agent dev platform → portable `agentscope.pipeline_rollup/v1` → TraceBench **`agentscope-discover-import`** → **`discover-ship-gate`**.

Each **pipeline stage** row needs full participant budget, message routing budget, and pipeline message ceiling on the pinned **pipeline_id + distribution_profile + model_profile**.

```bash
PYTHONPATH=src python -m tracebench agentscope-discover-import \
  examples/agentscope/hold-sketch.json --json-out /tmp/agentscope-discover.json
```

Pinned hold: `examples/agentscope/hold-sketch.json`. Hub: `AGENTSCOPE_DISCOVER_COMPOSE.md`.