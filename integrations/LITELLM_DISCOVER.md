# LiteLLM discover import

Trend slice for [BerriAI/litellm](https://github.com/BerriAI/litellm) router deployments → portable `litellm.router_deployment_rollup/v1` → TraceBench **`litellm-discover-import`** → **`discover-ship-gate`**.

Each **deployment** row needs `requests_observed == requests_required` and success-rate floor (default 850 milli). Distinct from Helicone gateway *property* rollups and live proxy routing.

```bash
PYTHONPATH=src python -m tracebench litellm-discover-import \
  examples/litellm/hold-sketch.json --json-out /tmp/litellm-discover.json
```

Pinned hold: `examples/litellm/hold-sketch.json`. Hub: `LITELLM_DISCOVER_COMPOSE.md`.