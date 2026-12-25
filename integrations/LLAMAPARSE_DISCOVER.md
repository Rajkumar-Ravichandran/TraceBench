# LlamaParse discover import

Trend slice for [run-llama/llama_parse](https://github.com/run-llama/llama_parse) document parsing API → portable `llamaparse.document_rollup/v1` → TraceBench **`llamaparse-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench llamaparse-discover-import \
  examples/llamaparse/hold-sketch.json --json-out /tmp/llamaparse-discover.json
```

Pinned hold: `examples/llamaparse/hold-sketch.json`. Hub: `LLAMAPARSE_DISCOVER_COMPOSE.md`.