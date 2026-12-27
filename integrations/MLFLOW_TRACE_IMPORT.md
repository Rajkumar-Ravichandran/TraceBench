# MLflow saved trace import

TraceBench reads a local MLflow trace export and applies its existing deterministic suite. The importer uses only the Python standard library. It does not connect to MLflow, need an API key, or send trace content to a service.

Export JSON Lines from an MLflow tracking server with the MLflow CLI:

```bash
mlflow traces search --experiment-id 1 --output jsonl --all-pages > traces.jsonl
tracebench score --suite eval/suite.json --traces traces.jsonl --json-out output/mlflow-score.json
```

TraceBench also reads one `mlflow.entities.Trace.to_json()` document and the CLI JSON array format. The saved trace envelope must contain `info` and `data.spans`. The importer accepts current span records with base64-encoded OpenTelemetry IDs and nanosecond timestamps. It also accepts the documented legacy span schema with `context`, `parent_id`, and older timestamp fields.

The importer keeps span parentage, attributes, events, links, status, and timestamps. It maps hexadecimal or base64 IDs to the same lowercase hexadecimal form used by the OTLP reader. It decodes MLflow's JSON-encoded attribute values to restore their types. Raw strings from third-party OTel clients remain strings. For an explicit `mlflow.spanType: TOOL` span, it uses the span name as the tool name when no standard tool-name attribute exists. It supports MLflow `tr-` and location-qualified linked trace IDs. The location stays in the link attributes. Add `tracebench.case_id` or `test.case_id` to an attribute when a suite needs an explicit case match.

An active MLflow span can have no end time. TraceBench preserves the span as incomplete timing and marks the full trace `timing_complete: false`. Its internal end value equals its start value because the shared span model requires an integer. Timing-dependent assertions then return `not_evaluable`. TraceBench does not infer an end time.

Input is limited to 25 MiB, nesting is limited to 128 levels, and duplicate JSON keys are rejected. Trace exports can contain prompts, responses, and other private data. Review the source file before you share a report. TraceBench report redaction does not remove data from the original export.

This is an input adapter. It is not a full MLflow schema validator and does not import MLflow assessments as TraceBench assertions. Use OTLP export when you need MLflow's documented OpenTelemetry export path.

References:

- [MLflow Trace entity and JSON methods](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.entities.html)
- [MLflow trace search JSON and JSONL options](https://mlflow.org/docs/latest/api_reference/cli.html)
- [MLflow OTLP trace export](https://mlflow.org/docs/latest/genai/tracing/opentelemetry/export)
