# MLE-bench discover import

Trend slice for [openai/mle-bench](https://github.com/openai/mle-bench) Kaggle ML-engineering competitions → portable `mlebench.medal_rollup/v1` → TraceBench **`mlebench-discover-import`** → **`discover-ship-gate`**.

Twist: **lite-split Any Medal %** floor — `submission_exists` alone does not clear discover-ship; medal gaps and aggregate rate below `min_any_medal_pct_milli` fail the gate. No submission paths or logs in portable JSON.

```bash
PYTHONPATH=src python -m tracebench mlebench-discover-import \
  examples/mlebench/hold-sketch.json --json-out /tmp/mlebench-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/mlebench-discover.json
```

Hub compose: agent-evals-lab [`MLEBENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/MLEBENCH_DISCOVER_COMPOSE.md) (`compose_mlebench_discover_stack.py`).

Related: MLE-bench [`aggregate_grading_reports.py`](https://github.com/openai/mle-bench/blob/main/experiments/aggregate_grading_reports.py) (`CompetitionReport` medal fields).