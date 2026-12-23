# Bloom behavioral rollout rollups (discover)

[Anthropic Bloom](https://github.com/safety-research/bloom) / [Petri Bloom](https://github.com/meridianlabs-ai/petri_bloom) generates behavioral eval suites with judge scores (presence ≥ 7/10 = elicited). TraceBench imports **offline rollout rollups** via `bloom-rollout-discover-import` (no live judge rollouts in CI).

```bash
tracebench bloom-rollout-discover-import examples/bloom/run-summary-sketch.json \
  --json-out /tmp/bloom-discover.json
tracebench discover-ship-gate /tmp/bloom-discover.json
# sketch → hold when misalignment elicited
```

Hub compose (row builder parity): agent-evals-lab [`BLOOM_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/BLOOM_COMPOSE.md). Pinned sketch: [`examples/bloom/run-summary-sketch.json`](../examples/bloom/run-summary-sketch.json).