# PandaProbe eval-run rollups (discover)

Trend slice for [chirpz-ai/pandaprobe](https://github.com/chirpz-ai/pandaprobe) trace/session eval batches → portable `pandaprobe.eval_run_rollup/v1` → TraceBench **`pandaprobe-discover-import`** → **`discover-ship-gate`**.

No PandaProbe Docker stack or LLM-as-judge calls in TraceBench CI — offline eval-run distill JSON only.

Pinned hold sketch: [`examples/pandaprobe/hold-sketch.json`](../examples/pandaprobe/hold-sketch.json). Hub compose: [`PANDAPROBE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/PANDAPROBE_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench pandaprobe-discover-import \
  examples/pandaprobe/hold-sketch.json --json-out /tmp/pp-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/pp-discover.json
```

Pairs with [TRACELY_DISCOVER.md](TRACELY_DISCOVER.md) and [EVALVIEW.md](EVALVIEW.md).