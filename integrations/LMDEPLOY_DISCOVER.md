# LMDeploy discover import

Trend slice for [InternLM/lmdeploy](https://github.com/InternLM/lmdeploy) efficient LLM deployment / TurboMind → portable `lmdeploy.pipeline_rollup/v1` → TraceBench **`lmdeploy-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench lmdeploy-discover-import \
  examples/lmdeploy/hold-sketch.json --json-out /tmp/lmdeploy-discover.json
```

Pinned hold: `examples/lmdeploy/hold-sketch.json`. Hub: `LMDEPLOY_DISCOVER_COMPOSE.md`.