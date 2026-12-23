# NeMo Gym discover (portable eval rollup)

Trend slice for [NVIDIA-NeMo/Gym](https://github.com/NVIDIA-NeMo/Gym) repeat-aware environment evals → portable `nemogym.eval_rollup/v1` → TraceBench **`nemogym-discover-import`** → **`discover-ship-gate`**.

Complements Harbor [`HARBOR_RUN_DISCOVER.md`](HARBOR_RUN_DISCOVER.md) and SkillsBench [`SKILLSBENCH_DISCOVER.md`](SKILLSBENCH_DISCOVER.md). Live `nemo-gym` servers and sandboxes stay out of CI.

Pinned hold sketch: [`examples/nemogym/hold-sketch.json`](../examples/nemogym/hold-sketch.json). Hub compose: [`NEMOGYM_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/NEMOGYM_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench nemogym-discover-import \
  examples/nemogym/hold-sketch.json --json-out /tmp/ng-discover.json
```