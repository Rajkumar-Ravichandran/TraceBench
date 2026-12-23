# RouteLLM discover import

Trend slice for [lm-sys/RouteLLM](https://github.com/lm-sys/RouteLLM) router evaluation → portable `routellm.route_eval_rollup/v1` → TraceBench **`routellm-discover-import`** → **`discover-ship-gate`**.

Each **route policy** row needs full query sample coverage and win-rate floor on the pinned **router_id + benchmark_name** (vs LiteLLM `router_deployment_rollup` deployment success rates).

```bash
PYTHONPATH=src python -m tracebench routellm-discover-import \
  examples/routellm/hold-sketch.json --json-out /tmp/routellm-discover.json
```

Pinned hold: `examples/routellm/hold-sketch.json`. Hub: `ROUTELLM_DISCOVER_COMPOSE.md`.