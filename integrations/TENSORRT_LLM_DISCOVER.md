# TensorRT-LLM discover import

Trend slice for [NVIDIA/TensorRT-LLM](https://github.com/NVIDIA/TensorRT-LLM) optimized TRT inference engines → portable `tensorrt_llm.engine_rollup/v1` → TraceBench **`tensorrt-llm-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench tensorrt-llm-discover-import \
  examples/tensorrt-llm/hold-sketch.json --json-out /tmp/tensorrt-llm-discover.json
```

Pinned hold: `examples/tensorrt-llm/hold-sketch.json`. Hub: `TENSORRT_LLM_DISCOVER_COMPOSE.md`.