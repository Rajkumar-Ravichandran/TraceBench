# Import a saved MLflow GenAI evaluation result

MLflow's `EvaluationResult.result_df` contains per-row results. This import makes a local,
privacy-minimized coverage report from a saved `mlflow.genai.evaluate()` result. It does not
connect to a tracking server, run scorers, or need the MLflow package in TraceBench.

## Export from the MLflow process

The JSON export keeps the full result rows as input. Treat the export as sensitive. It can
contain inputs, outputs, traces, rationales, and error text. The TraceBench report omits those
fields by default.

```python
import json
from pathlib import Path

import mlflow

# `result` is the EvaluationResult returned by mlflow.genai.evaluate(...).
# Use each result_df assessment name. These names usually match scorer names.
if result.result_df is None:
    raise ValueError("MLflow did not return a per-row result table")
assessment_names = ["correctness", "safety"]
rows = json.loads(
    result.result_df.to_json(
        orient="records", date_format="iso", double_precision=15
    )
)
export = {
    "schema_version": 1,
    "ml_schema": "tracebench.mlflow_genai_eval_export/v1",
    "run_id": result.run_id,
    "experiment_name": "support-assistant-evals",
    "model_id": "models:/support-assistant/3",
    "mlflow_version": mlflow.__version__,
    "assessment_names": assessment_names,
    "metrics": result.metrics,
    "rows": rows,
}
Path("mlflow-evaluation-export.json").write_text(
    json.dumps(export, ensure_ascii=False, allow_nan=False) + "\n",
    encoding="utf-8",
)
```

Set `assessment_names` to the assessment-name prefixes used in the result table. For a custom
scorer that returns feedback under a different name, use that feedback name. Keep the `assessments`
field from each result row. The importer needs its `mlflow.assessment.sourceRunId` metadata to
separate feedback from this run from prior feedback and dataset expectations.

## Import and inspect

```bash
tracebench mlflow-evaluation-import mlflow-evaluation-export.json \
  --json-out output/mlflow-evaluation-audit.json
```

The report counts scored, unscored, errored, partial, empty, overridden, and unverified rows for
each assessment name. These row states are separate and sum to the input row count. It includes
run metrics and trace or request IDs when they exist. It omits
inputs, outputs, full spans, rationales, and error messages. It omits score values unless you add
`--include-values`. Score values can contain private text.

The importer does not infer a pass rate or a pass/fail result. MLflow supports custom scorer
`pass_if` rules, so a value such as `0.8` has no universal pass meaning. A missing score can also
have more than one cause. The report marks a row `unscored` when the export has no current-run
feedback and `unverified_feedback` when it has feedback from another or unrecorded run. It does
not guess a prediction or logging failure from that evidence.

The committed [`evaluation-result-export.json`](../examples/mlflow/evaluation-result-export.json)
uses synthetic data. Its source includes input and output text so tests can verify that the
generated report omits that text.
