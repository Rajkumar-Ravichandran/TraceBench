# PaddleOCR discover import

Trend slice for [PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) det+rec OCR stack → portable `paddleocr.line_rollup/v1` → TraceBench **`paddleocr-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench paddleocr-discover-import \
  examples/paddleocr/hold-sketch.json --json-out /tmp/paddleocr-discover.json
```

Pinned hold: `examples/paddleocr/hold-sketch.json`. Hub: [PADDLEOCR_DISCOVER_COMPOSE.md](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/PADDLEOCR_DISCOVER_COMPOSE.md).