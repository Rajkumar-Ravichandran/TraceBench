# LanceDB discover import

Trend slice for [lancedb/lancedb](https://github.com/lancedb/lancedb) columnar vector tables → portable `lancedb.table_rollup/v1` → TraceBench **`lancedb-discover-import`** → **`discover-ship-gate`**.

```bash
PYTHONPATH=src python -m tracebench lancedb-discover-import \
  examples/lancedb/hold-sketch.json --json-out /tmp/lancedb-discover.json
```

Pinned hold: `examples/lancedb/hold-sketch.json`. Hub: `LANCEDB_DISCOVER_COMPOSE.md`.