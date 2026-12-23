# MLflow GenAI discover import

Trend slice for [mlflow/mlflow](https://github.com/mlflow/mlflow) GenAI evaluation (`mlflow.genai.evaluate` scorers) → portable `mlflow.genai_scorer_rollup/v1` → TraceBench **`mlflow-discover-import`** → **`discover-ship-gate`**.

Each **scorer** (LLM judge) row needs `assessments_observed == assessments_required` and pass-rate floor (default 850 milli). Distinct from DeepEval golden metrics, Opik experiment dataset items, and Phoenix playground span evaluators.

```bash
PYTHONPATH=src python -m tracebench mlflow-discover-import \
  examples/mlflow/hold-sketch.json --json-out /tmp/mlflow-discover.json
```

Pinned hold: `examples/mlflow/hold-sketch.json`. Hub: `MLFLOW_DISCOVER_COMPOSE.md`.