# Uber ADR detector discover import

[uber/ADR](https://github.com/uber/ADR) **ADR-Bench** scores enterprise agent-security detectors (dual-agent triage + reasoning) with per-task confusion-matrix outcomes. TraceBench does **not** run MCP benchmarks or detector LLMs in CI; it imports a **portable detector rollup** (`adr.detector_report/v1`, `schema_version` 1).

```bash
tracebench adr-detector-discover-import examples/adr-detector/hold-sketch.json \
  --json-out /tmp/adr-detector-discover.json
tracebench discover-ship-gate /tmp/adr-detector-discover.json
```

**Twist:** discover **hold** on **false negatives** (missed attacks) before promoting detector configs — complementary to [ADR_BENCH_RUN_DISCOVER.md](ADR_BENCH_RUN_DISCOVER.md) execution rollups and [AGENTDOJO_DISCOVER.md](AGENTDOJO_DISCOVER.md) suite pairs.

Sketch: [`examples/adr-detector/hold-sketch.json`](../examples/adr-detector/hold-sketch.json). Hub compose: [`ADR_DETECTOR_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/ADR_DETECTOR_DISCOVER_COMPOSE.md). Ledger: `github-portfolio/TREND_LEDGER.jsonl`.