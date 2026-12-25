# Nougat discover import

Trend slice for [facebookresearch/nougat](https://github.com/facebookresearch/nougat) academic PDF→markdown LaTeX → portable `nougat.block_rollup/v1` → TraceBench **`nougat-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench nougat-discover-import \
  examples/nougat/hold-sketch.json --json-out /tmp/nougat-discover.json
```

Pinned hold: `examples/nougat/hold-sketch.json`. Hub: [NOUGAT_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/NOUGAT_DISCOVER_COMPOSE.md).