# Ollama model-layer pull discover (trend)

Trend slice for [ollama/ollama](https://github.com/ollama/ollama) local model pull & serve runtime → portable `ollama.pull_rollup/v1` → TraceBench **`ollama-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench ollama-discover-import \
  examples/ollama/hold-sketch.json --json-out /tmp/ollama-discover.json
```

Pinned hold: `examples/ollama/hold-sketch.json`. Hub: [OLLAMA_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/OLLAMA_DISCOVER_COMPOSE.md).