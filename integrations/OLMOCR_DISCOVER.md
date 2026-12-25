# olmOCR discover import

Trend slice for [allenai/olmocr](https://github.com/allenai/olmocr) VLM-based PDF OCR pipeline → portable `olmocr.page_rollup/v1` → TraceBench **`olmocr-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench olmocr-discover-import \
  examples/olmocr/hold-sketch.json --json-out /tmp/olmocr-discover.json
```

Pinned hold: `examples/olmocr/hold-sketch.json`. Hub: [OLMOCR_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/OLMOCR_DISCOVER_COMPOSE.md).