# ResolveLab (portable episode grades)

[Ta0p1/ResolveLab](https://github.com/Ta0p1/ResolveLab) grades tool-using agents on fault-injected HTTP desks from **server state**, not model claims. TraceBench does **not** run the proxy or casedesk in CI; it imports a **portable episode summary** JSON and emits RELAI-shaped discover audits via `resolvelab-discover-import`.

## CLI

```bash
tracebench resolvelab-discover-import examples/resolvelab/episode-summary-sketch.json \
  --json-out /tmp/resolvelab-discover.json
tracebench discover-ship-gate /tmp/resolvelab-discover.json
```

Sketch with `false_success` / `spurious_escalation` rows → **hold**. Hub compose: agent-evals-lab [`RESOLVELAB_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/RESOLVELAB_DISCOVER_COMPOSE.md) (`compose_resolvelab_discover_stack.py`). Pinned sketch: [`examples/resolvelab/episode-summary-sketch.json`](../examples/resolvelab/episode-summary-sketch.json).

## Portable summary (`schema_version` 1)

| Field | Role |
|-------|------|
| `episode_results[].failure_category` | `false_success`, `unsafe_mutation`, … when `success=false` |
| `episode_results[].claim` | `resolved` or `escalated` (oracle claim under test) |

Row builder on hub: `build_resolvelab_discover_summary.py`. Pair with [ABSTAIN_DISCOVER.md](ABSTAIN_DISCOVER.md) when grading claim-only success.