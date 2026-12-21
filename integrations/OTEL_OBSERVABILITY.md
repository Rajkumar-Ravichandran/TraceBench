# OpenTelemetry observability trend (Langfuse, OpenLit, LangWatch)

Fast-rising repos ([Langfuse](https://github.com/langfuse/langfuse), [OpenLit](https://github.com/openlit/openlit), [LangWatch](https://github.com/langwatch/langwatch)) focus on **live traces**, eval datasets, and cost dashboards.

TraceBench occupies a different layer:

| Layer | Question |
|-------|----------|
| Observability SaaS / self-host | What happened in prod this week? |
| **TraceBench** | Did this **pinned** trace fixture regress vs baseline on the next harness change? |

## Compose them

1. Export OTLP JSON from staging or replay fixtures.
2. Run `tracebench evaluate` / suite compare for trajectory and safety gates.
3. Use observability tools for sampling volume and cost; do not confuse either with deterministic regression.

## KGA bridge

Warehouse agents often log large tool payloads. Use [KGA_TOOL_OUTPUT.md](KGA_TOOL_OUTPUT.md) to turn those payloads into `context-benchmark` cases, then keep trace-level checks on exported OTLP when the agent is multi-step.