# ParseBench discover import

[run-llama/ParseBench](https://github.com/run-llama/ParseBench) evaluates PDF parsing pipelines with ParseBench 2 **six-dimension** `_next_score.json` rollups (text, formatting, tables, charts, layout, forms). TraceBench does **not** run inference or full `evaluation run --next` in CI; it imports a **portable dimension rollup** (`schema_version` 1) via `parsebench-discover-import`.

```bash
tracebench parsebench-discover-import examples/parsebench/hold-sketch.json \
  --json-out /tmp/parsebench-discover.json
tracebench discover-ship-gate /tmp/parsebench-discover.json
```

**Twist:** chart/document pipelines (gemma ChartScope, CCT UI copy) can gate on offline ParseBench dimension failures → hold before shipping model-generated assets.

Sketch: [`examples/parsebench/hold-sketch.json`](../examples/parsebench/hold-sketch.json). Hub compose: [`PARSEBENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/PARSEBENCH_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.