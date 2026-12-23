# Portkey discover import

Trend slice for [Portkey-AI/gateway](https://github.com/Portkey-AI/gateway) guardrail policies → portable `portkey.guardrail_policy_rollup/v1` → TraceBench **`portkey-discover-import`** → **`discover-ship-gate`**.

Each **policy** row needs `checks_observed == checks_required` and **clean-rate** floor (default 850 milli; `clean_count` = checks without guardrail block). Distinct from `litellm-discover-import` router deployments and `garak-discover-import` red-team probes.

```bash
PYTHONPATH=src python -m tracebench portkey-discover-import \
  examples/portkey/hold-sketch.json --json-out /tmp/portkey-discover.json
```

Pinned hold: `examples/portkey/hold-sketch.json`. Hub: `PORTKEY_DISCOVER_COMPOSE.md`.
