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

## Create reviewable regression seeds from assessments

MLflow 3.19 trace exports can include `info.assessments`. Create a local seed artifact with:

```bash
tracebench mlflow-assessment-seed examples/mlflow-assessment-seed.json \
  --json-out output/mlflow-assessment-seed.json
```

The output has the `tracebench.mlflow_assessment_seed` schema. By default, it stores source trace IDs and SHA-256 digests. It does not copy full spans. Use `--include-source-traces` only when you need source spans in the artifact. The full trace can contain private data. Each supported expectation becomes a candidate case with its trace ID, assessment index, assessment ID, name, source, span ID, validity, override link, timestamps, rationale, and metadata when present. The expected value stays under `candidate_expected_value`. Every candidate has `review_status: needs_human_review` and `oracle_status: not_approved`. This command does not create runnable suite assertions or approve ground truth.

Feedback is classified as `feedback_only` and is never copied into a candidate expectation. An expectation is excluded when MLflow marks it invalid or another assessment points to it in `overrides`. Issue references, superseded expectations, malformed records, and assessments with ambiguous types appear in `review_items` with a reason. A missing `info.assessments` field means there are no assessments. A non-array field or malformed trace structure fails the import. JSON/JSONL duplicate keys and non-finite numeric constants are rejected by the existing MLflow reader.

The wire format follows MLflow 3.19 `TraceInfo.assessments` and `Assessment.to_dictionary()` fields: `assessment_id`, `assessment_name`, `source`, optional `span_id`, `valid`, `overrides`, timestamps, rationale, metadata, and exactly one typed payload among `expectation`, `feedback`, and `issue`. Expectation values use `expectation.value` for direct values or `expectation.serialized_value` with `serialization_format: JSON_FORMAT` for structured values. Other serialized formats and malformed JSON are classified in `review_items`. This is a bounded adapter, not a complete MLflow schema validator. It needs no MLflow package, network, tracking server, API key, or hosted model.

The example uses synthetic values. Candidate values, rationale, and metadata can contain private data. Artifacts created with `--include-source-traces` also contain raw spans, which can include prompts, responses, and tool inputs. Keep sensitive artifacts local or review them before sharing.

References:

- [MLflow 3.19 release notes](https://www.mlflow.org/releases/3.19.0/)
- [MLflow 3.19 TraceInfo source](https://github.com/mlflow/mlflow/blob/v3.19.0/mlflow/entities/trace_info.py)
- [MLflow 3.19 Assessment source](https://github.com/mlflow/mlflow/blob/v3.19.0/mlflow/entities/assessment.py)
- [MLflow Assessment API](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.entities.html)

References:

- [MLflow Trace entity and JSON methods](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.entities.html)
- [MLflow trace search JSON and JSONL options](https://mlflow.org/docs/latest/api_reference/cli.html)
- [MLflow OTLP trace export](https://mlflow.org/docs/latest/genai/tracing/opentelemetry/export)
