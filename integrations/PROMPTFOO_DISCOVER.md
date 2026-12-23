# Promptfoo discover import

Trend slice for [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) YAML assertions → portable `promptfoo.assertion_rollup/v1` → TraceBench **`promptfoo-discover-import`** → **`discover-ship-gate`**.

Each **assertion** row needs `prompts_observed == prompts_required` and pass-rate floor (default 850 milli). Distinct from Microsoft ASSERT dimension flags and offline `deterministic-gates.yaml` hooks in [PROMPTFOO.md](PROMPTFOO.md).

```bash
PYTHONPATH=src python -m tracebench promptfoo-discover-import \
  examples/promptfoo/hold-sketch.json --json-out /tmp/promptfoo-discover.json
```

Pinned hold: `examples/promptfoo/hold-sketch.json`. Hub: `PROMPTFOO_DISCOVER_COMPOSE.md`.