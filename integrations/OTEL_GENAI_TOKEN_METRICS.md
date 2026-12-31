# OpenTelemetry GenAI token metric report

TraceBench reads OTLP JSON `resourceMetrics` and reports the GenAI token data points defined by
the standalone semantic conventions v0.1.0. It supports the five usage counters, the two
per-inference histograms, and the embeddings input-token histogram. The conventions have
development status and can change.

Run the local report:

```bash
tracebench genai-token-metrics metrics.otlp.json
tracebench genai-token-metrics metrics.otlp.json --json-out output/token-metrics.json
```

Each data point remains separate. The report includes its metric name, kind, time bounds, value or
histogram buckets, service name, and selected safe attributes. It does not copy arbitrary metric
attributes. It counts the legacy `gen_ai.client.token.usage` metric but does not guess its meaning.

The report does not join metrics to trace cases. OTLP metrics do not provide the trace or case
identity needed for that join. It does not sum cumulative snapshots or add cache and reasoning
subsets to input and output totals. It reports histogram buckets without claiming exact percentiles.
It does not estimate cost because it has no provider price or billing data. Treat these reports as
local telemetry summaries, not billing records.
