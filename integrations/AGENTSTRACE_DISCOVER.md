# agent-strace session review (discover)

Trend slice for [Siddhant-K-code/agent-trace](https://github.com/Siddhant-K-code/agent-trace) PR session review → portable `agentstrace.session_review_rollup/v1` → TraceBench **`agentstrace-discover-import`** → **`discover-ship-gate`**.

Complements [AGENT_TRACE.md](AGENT_TRACE.md) (workflow) and TraceBench `context-pr-evidence` (compression retention). No agent-strace CLI or `.agent-traces/` reads in TraceBench CI.

Pinned hold sketch: [`examples/agentstrace/hold-sketch.json`](../examples/agentstrace/hold-sketch.json). Hub compose: [`AGENTSTRACE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AGENTSTRACE_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench agentstrace-discover-import \
  examples/agentstrace/hold-sketch.json --json-out /tmp/as-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/as-discover.json
```