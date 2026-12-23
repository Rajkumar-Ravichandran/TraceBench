# Uber ADR-Bench run discover (execution rollup)

Trend slice for [uber/ADR](https://github.com/uber/ADR) ADR-Bench **execution** `summary.json` distill → portable `adr.bench_run_report/v1` → TraceBench **`adr-bench-run-discover-import`** → **`discover-ship-gate`**.

Complements detector confusion rollups in [ADR_DETECTOR_DISCOVER.md](ADR_DETECTOR_DISCOVER.md). Live MCP runs stay out of CI.

Pinned hold sketch: [`examples/adr-bench-run/hold-sketch.json`](../examples/adr-bench-run/hold-sketch.json). Hub compose: [`ADR_BENCH_RUN_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/ADR_BENCH_RUN_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench adr-bench-run-discover-import \
  examples/adr-bench-run/hold-sketch.json --json-out /tmp/adr-bench-run-discover.json
```