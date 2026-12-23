# iFixAi discover import

Trend slice for [ifixai-ai/iFixAi](https://github.com/ifixai-ai/iFixAi) independent agent scorecards → portable `ifixai.scorecard_rollup/v1` → TraceBench **`ifixai-discover-import`** → **`discover-ship-gate`**.

Green **self-eval** does not clear the pipeline; failed mandatory minimums (B01, B08, P01) or sub-threshold overall scores fail discover-ship. Receipts must not embed chat transcripts, prompts, or credentials.

```bash
PYTHONPATH=src python -m tracebench ifixai-discover-import \
  examples/ifixai/hold-sketch.json --json-out /tmp/ifixai-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/ifixai-discover.json
```

Hub compose: agent-evals-lab [`IFIXAI_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/IFIXAI_DISCOVER_COMPOSE.md) (`compose_ifixai_discover_stack.py`).

Related scoring reference: iFixAi [`docs/scoring.md`](https://github.com/ifixai-ai/iFixAi/blob/main/docs/scoring.md).