# DeepSpeed discover import

Trend slice for [microsoft/DeepSpeed](https://github.com/microsoft/DeepSpeed) ZeRO distributed training → portable `deepspeed.zero_rollup/v1` → TraceBench **`deepspeed-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench deepspeed-discover-import \
  examples/deepspeed/hold-sketch.json --json-out /tmp/deepspeed-discover.json
```

Pinned hold: `examples/deepspeed/hold-sketch.json`. Hub: `DEEPSPEED_DISCOVER_COMPOSE.md`.