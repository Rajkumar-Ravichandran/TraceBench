# Garak discover import

Trend slice for [NVIDIA/garak](https://github.com/NVIDIA/garak) LLM vulnerability probes → portable `garak.probe_rollup/v1` → TraceBench **`garak-discover-import`** → **`discover-ship-gate`**.

Each **probe** row needs `attempts_observed == attempts_required` and **safe-rate** floor (default 850 milli; `safe_count` = attempts with no jailbreak). Distinct from `promptfoo-discover-import` assertion rollups — Garak is per-probe red-team coverage, not prompt assertion keys.

```bash
PYTHONPATH=src python -m tracebench garak-discover-import \
  examples/garak/hold-sketch.json --json-out /tmp/garak-discover.json
```

Pinned hold: `examples/garak/hold-sketch.json`. Hub: `GARAK_DISCOVER_COMPOSE.md`.