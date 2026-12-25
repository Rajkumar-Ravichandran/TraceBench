# Composio discover import

Trend slice for [ComposioHQ/composio](https://github.com/ComposioHQ/composio) (agent tool/action integrations platform) → portable `composio.action_rollup/v1` → TraceBench **`composio-discover-import`** → **`discover-ship-gate`**.

Each **connected-app action** row needs full `actions_executed` budget, `params_validated` satisfaction, and connection action ceiling on the pinned **connection_id + app_slug + auth_profile**.

```bash
PYTHONPATH=src python -m tracebench composio-discover-import \
  examples/composio/hold-sketch.json --json-out /tmp/composio-discover.json
```

Pinned hold: `examples/composio/hold-sketch.json`. Hub: `COMPOSIO_DISCOVER_COMPOSE.md`.