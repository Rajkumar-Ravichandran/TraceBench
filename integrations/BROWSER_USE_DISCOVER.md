# browser-use discover import

Trend slice for [browser-use/browser-use](https://github.com/browser-use/browser-use) browser automation agents → portable `browser_use.navigation_step_rollup/v1` → TraceBench **`browser-use-discover-import`** → **`discover-ship-gate`**.

Each **DOM/navigation step** row needs full action coverage, zero selector-miss spike, and screenshot-fallback ceiling on the pinned **session_id + browser_profile + start_url**.

```bash
PYTHONPATH=src python -m tracebench browser-use-discover-import \
  examples/browser-use/hold-sketch.json --json-out /tmp/browser-use-discover.json
```

Pinned hold: `examples/browser-use/hold-sketch.json`. Hub: `BROWSER_USE_DISCOVER_COMPOSE.md`.