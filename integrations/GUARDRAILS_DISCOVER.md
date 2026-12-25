# Guardrails discover import

Trend slice for [guardrails-ai/guardrails](https://github.com/guardrails-ai/guardrails) LLM validation rails → portable `guardrails.validator_rollup/v1` → TraceBench **`guardrails-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench guardrails-discover-import \
  examples/guardrails/hold-sketch.json --json-out /tmp/guardrails-discover.json
```

Pinned hold: `examples/guardrails/hold-sketch.json`. Hub: `GUARDRAILS_DISCOVER_COMPOSE.md`.