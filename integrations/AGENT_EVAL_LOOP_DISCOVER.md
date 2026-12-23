# RELAI agent-eval-loop discover (summarize compare)

Trend slice for [relai-ai/agent-eval-loop](https://github.com/relai-ai/agent-eval-loop): offline distill of Harbor **`summarize.py --json`** comparison rows → portable `relai_loop.compare_report/v1` → TraceBench **`agent-eval-loop-discover-import`** → **`discover-ship-gate`**.

Complements per-trial [`RSI_EVAL_DISCOVER.md`](RSI_EVAL_DISCOVER.md) and the trace export note in [`AGENT_EVAL_LOOP.md`](AGENT_EVAL_LOOP.md).

Pinned hold sketch: [`examples/agent-eval-loop/hold-sketch.json`](../examples/agent-eval-loop/hold-sketch.json). Hub compose: [`AGENT_EVAL_LOOP_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AGENT_EVAL_LOOP_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench agent-eval-loop-discover-import \
  examples/agent-eval-loop/hold-sketch.json --json-out /tmp/relai-loop-discover.json
```