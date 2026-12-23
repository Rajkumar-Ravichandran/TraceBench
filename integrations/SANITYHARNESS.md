# SanityHarness trend (portable discover)

[SanityHarness](https://github.com/lemon07r/SanityHarness) runs compact multi-language coding-agent tasks in Docker with weighted scoring and `summary.json` eval output.

TraceBench does **not** run `sanity eval` in CI (Docker, agents, API keys). It imports a **portable summary** JSON (per-task `success`, `status`, optional `failure_reason`, `language`) and emits RELAI-shaped discover audits via `sanityharness-discover-import`.

Map upstream `summary.json` fields: `results[].task` → `task_id`, derive `language` from the task prefix, map `pass` / `partial_pass` → `success: true`, other statuses → `success: false`.

## CLI

```bash
tracebench sanityharness-discover-import examples/sanityharness/summary-sketch.json \
  --json-out /tmp/sanityharness-discover.json
```

Hub compose (row builder parity): agent-evals-lab [`SANITYHARNESS_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SANITYHARNESS_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/sanityharness/summary-sketch.json`](../examples/sanityharness/summary-sketch.json).

Pair with [`HARBOR_RUN_DISCOVER.md`](HARBOR_RUN_DISCOVER.md) when comparing Harbor-family harnesses; weighted scores stay in upstream `summary.json`.