# RagaAI Catalyst discover import

Trend slice for [raga-ai-hub/RagaAI-Catalyst](https://github.com/raga-ai-hub/RagaAI-Catalyst) experiment eval metrics → portable `ragaai_catalyst.experiment_metric_rollup/v1` → TraceBench **`ragaai-catalyst-discover-import`** → **`discover-ship-gate`**.

Each **experiment metric column** needs full dataset row coverage and pass-rate floor on the pinned **project + dataset + experiment** (vs DeepEval golden pytest metrics).

```bash
PYTHONPATH=src python -m tracebench ragaai-catalyst-discover-import \
  examples/ragaai-catalyst/hold-sketch.json --json-out /tmp/ragaai-catalyst-discover.json
```

Pinned hold: `examples/ragaai-catalyst/hold-sketch.json`. Hub: `RAGAAI_CATALYST_DISCOVER_COMPOSE.md`.