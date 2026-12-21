# Agent Context Graph (ACG) discover import

Offline RELAI audit from portable ACG benchmark summaries (no MCP/SQLite in TraceBench CI).

```bash
tracebench acg-discover-import examples/acg/summary-sketch.json \
  --json-out /tmp/acg-discover-audit.json
```

Producer: [agent-context-graph](https://github.com/Rajkumar-Ravichandran/agent-context-graph) — `eval/build_portfolio_discover_summary.py` or `acg export-discover`.

Gate fails when sketch tasks fail, `acg_verified` is false, or `need_graph.required_evidence` is not covered by `node_ids`.

Sketch index: [`examples/portable-discover/README.md`](../examples/portable-discover/README.md).