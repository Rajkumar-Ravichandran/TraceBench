# vLLM discover import

Trend slice for [vllm-project/vllm](https://github.com/vllm-project/vllm) PagedAttention LLM serving → portable `vllm.scheduler_rollup/v1` → TraceBench **`vllm-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench vllm-discover-import \
  examples/vllm/hold-sketch.json --json-out /tmp/vllm-discover.json
```

Pinned hold: `examples/vllm/hold-sketch.json`. Hub: `VLLM_DISCOVER_COMPOSE.md`.