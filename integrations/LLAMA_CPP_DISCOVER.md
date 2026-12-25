# llama.cpp discover import

Trend slice for [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp) edge/local GGUF inference → portable `llama_cpp.slot_rollup/v1` → TraceBench **`llama-cpp-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench llama-cpp-discover-import \
  examples/llama-cpp/hold-sketch.json --json-out /tmp/llama-cpp-discover.json
```

Pinned hold: `examples/llama-cpp/hold-sketch.json`. Hub: [LLAMA_CPP_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/LLAMA_CPP_DISCOVER_COMPOSE.md).