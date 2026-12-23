# Evidently discover import

Trend slice for [evidentlyai/evidently](https://github.com/evidentlyai/evidently) LLM test descriptors → portable `evidently.descriptor_rollup/v1` → TraceBench **`evidently-discover-import`** → **`discover-ship-gate`**.

Each **descriptor** row needs `samples_observed == samples_required` and pass-rate floor on the pinned **project snapshot** (vs Ragas `dataset_label` / per-metric rollup).

```bash
PYTHONPATH=src python -m tracebench evidently-discover-import \
  examples/evidently/hold-sketch.json --json-out /tmp/evidently-discover.json
```

Pinned hold: `examples/evidently/hold-sketch.json`. Hub: `EVIDENTLY_DISCOVER_COMPOSE.md`.