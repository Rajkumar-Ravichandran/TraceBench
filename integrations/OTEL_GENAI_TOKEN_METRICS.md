# OpenTelemetry GenAI metric report

TraceBench reads OTLP JSON `resourceMetrics` and reports the GenAI metric data points defined by
the standalone semantic conventions v0.1.0. It supports five usage counters, three token-use
histograms, and the per-invocation `gen_ai.invoke_agent.inference_calls` and
`gen_ai.invoke_agent.tool_calls` histograms. The conventions have development status and can change.

Run the local report:

```bash
tracebench genai-metrics metrics.otlp.json
tracebench genai-metrics metrics.otlp.json --json-out output/genai-metrics.json
```

The older `genai-token-metrics` command remains available as an alias.

Each data point remains separate. The report includes its metric name, kind, unit, time bounds,
value or histogram buckets, service name, and selected safe attributes. It does not copy arbitrary
metric attributes. Agent call histograms describe one invocation each. Nested agents have their own
points, so do not sum parent and child measurements as if the parent includes child calls. TraceBench
counts the legacy `gen_ai.client.token.usage` metric but does not guess its meaning.

The report does not join metrics to trace cases. OTLP metrics do not provide the trace or case
identity needed for that join. It does not sum cumulative snapshots or add cache and reasoning
subsets to input and output totals. It reports histogram buckets without claiming exact percentiles.
It does not estimate cost because it has no provider price or billing data. Treat these reports as
local telemetry summaries, not billing records.
