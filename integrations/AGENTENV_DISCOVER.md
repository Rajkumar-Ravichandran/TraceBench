# AgentEnv Framework task eval rollups (discover)

Trend slice for [scaleapi/agentenv-framework](https://github.com/scaleapi/agentenv-framework) bundle task runs → portable `agentenv.task_eval_rollup/v1` → TraceBench **`agentenv-discover-import`** → **`discover-ship-gate`**.

No `agent-env` CLI, Docker gateway, or Hugging Face bundle downloads in TraceBench CI — only offline verifier episode distill JSON.

Pinned hold sketch: [`examples/agentenv/hold-sketch.json`](../examples/agentenv/hold-sketch.json). Hub compose: [`AGENTENV_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AGENTENV_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench agentenv-discover-import \
  examples/agentenv/hold-sketch.json --json-out /tmp/ae-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/ae-discover.json
```

Pairs with [HARBOR_RUN_DISCOVER.md](HARBOR_RUN_DISCOVER.md), [NEMOGYM_DISCOVER.md](NEMOGYM_DISCOVER.md), and [AGENT_EVAL_LOOP_DISCOVER.md](AGENT_EVAL_LOOP_DISCOVER.md).