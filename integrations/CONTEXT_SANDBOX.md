# context-sandbox-lab integration

Open companion for **tool-output context reduction** (sandbox + SQLite FTS5 + MCP), with pytest gates and a pre-built TraceBench benchmark overlay.

| Artifact | Location |
|----------|----------|
| Commit-pinned benchmark with `sandbox-fts` strategy | [tracebench-with-sandbox.json](https://github.com/Rajkumar-Ravichandran/context-sandbox-lab/blob/e519ff1410695b86b3d38d04f4759ca29e5bf54e/data/benchmarks/tracebench-with-sandbox.json) |
| Regenerate from this repo | `context-sandbox export-tracebench` (sibling checkout) |

```bash
curl -fsSL \
  https://raw.githubusercontent.com/Rajkumar-Ravichandran/context-sandbox-lab/e519ff1410695b86b3d38d04f4759ca29e5bf54e/data/benchmarks/tracebench-with-sandbox.json \
  -o /tmp/tracebench-with-sandbox.json
tracebench context-benchmark \
  /tmp/tracebench-with-sandbox.json \
  --json-out output/context-with-sandbox.json \
  --html-out output/context-with-sandbox.html
```

Use alongside OTLP trace suites — byte reduction does not replace safety or trajectory assertions.

## Measured result and limits

On the pinned two-case fixture, `sandbox-fts` retains all required evidence but produces 1,294 output bytes across six calls. The `full-output` baseline produces 543 bytes across two calls. This example shows that retrieval overhead can exceed the saved context for small outputs. It does not establish an efficiency gain. Test representative outputs before adopting the strategy.
