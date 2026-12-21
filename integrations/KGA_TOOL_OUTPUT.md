# knowledge-graph-data-agent tool output → context benchmark

[KGA](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent) can emit **TraceBench-compatible** `context-benchmark.json` files from raw SQL or tool text using the same `log-dedupe` call split as this repo.

## Export (KGA repo)

```bash
python eval/export_tracebench_context.py \
  --benchmark-id kga-sql-context-v1 \
  --case-id your-case \
  --input /path/to/query_result.txt \
  --evidence fcr_rate \
  --evidence "channel: chat" \
  --out /tmp/kga-context.json
```

See KGA `docs/integrations/TRACE_BENCH_CONTEXT.md`.

## Score (TraceBench)

```bash
tracebench context-benchmark /tmp/kga-context.json \
  --json-out output/kga-context.report.json \
  --html-out output/kga-context.html
```

## Smoke fixture in this repo

`examples/kga-sql-context-smoke.json` is checked in so CI can verify the schema without KGA installed.

## Twist vs observability dashboards

Langfuse/OpenLit-style tools **observe** live OTLP spans. This path **gates** compressed warehouse text before it reaches an agent: pass/fail is evidence recall on fixed phrases, not a latency chart alone.