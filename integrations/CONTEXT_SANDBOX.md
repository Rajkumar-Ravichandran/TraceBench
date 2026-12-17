# context-sandbox-lab integration

Open companion for **tool-output context reduction** (sandbox + SQLite FTS5 + MCP), with pytest gates and a pre-built TraceBench benchmark overlay.

| Artifact | Location |
|----------|----------|
| Benchmark with `sandbox-fts` strategy | [tracebench-with-sandbox.json](https://github.com/Rajkumar-Ravichandran/context-sandbox-lab/blob/main/data/benchmarks/tracebench-with-sandbox.json) |
| Regenerate from this repo | `context-sandbox export-tracebench` (sibling checkout) |

```bash
tracebench context-benchmark \
  https://raw.githubusercontent.com/Rajkumar-Ravichandran/context-sandbox-lab/main/data/benchmarks/tracebench-with-sandbox.json \
  --json-out output/context-with-sandbox.json \
  --html-out output/context-with-sandbox.html
```

Use alongside OTLP trace suites — byte reduction does not replace safety or trajectory assertions.