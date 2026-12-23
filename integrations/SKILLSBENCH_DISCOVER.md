# SkillsBench discover (portable eval rollup)

Trend slice for [benchflow-ai/skillsbench](https://github.com/benchflow-ai/skillsbench) BenchFlow task evals → portable `skillsbench.eval_rollup/v1` → TraceBench **`skillsbench-discover-import`** → **`discover-ship-gate`**.

Complements Harbor [`HARBOR_RUN_DISCOVER.md`](HARBOR_RUN_DISCOVER.md) and skill harness rows ([`AGENT_SKILLS_EVAL.md`](AGENT_SKILLS_EVAL.md), [`SKILLGRADE.md`](SKILLGRADE.md)). Modal / `bench eval` replay stays out of CI.

Pinned hold sketch: [`examples/skillsbench/hold-sketch.json`](../examples/skillsbench/hold-sketch.json). Hub compose: [`SKILLSBENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SKILLSBENCH_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench skillsbench-discover-import \
  examples/skillsbench/hold-sketch.json --json-out /tmp/sb-discover.json
```