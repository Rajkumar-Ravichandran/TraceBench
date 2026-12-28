# OpenTelemetry GenAI evaluation events

TraceBench can convert a saved `tracebench score` report to an OTLP JSON log export. This gives
OTel-compatible tools a standard event name and score fields without adding an OpenTelemetry SDK
dependency or sending data to a service.

```bash
tracebench evaluation-events-export output/score.json \
  --otlp-out output/evaluation-events.otlp.json

# Read the exported events with TraceBench.
tracebench evaluation-events output/evaluation-events.otlp.json
```

The exporter emits one `gen_ai.evaluation.result` log record per assertion. The
`gen_ai.evaluation.name` value is `tracebench.<assertion_type>`. It maps `pass` to a score of `1.0`
and `fail` to `0.0`. It maps `not_evaluable` to a label with no numeric score. These mappings are
specific to TraceBench. A consumer must not assume that all evaluation systems use the same score
range.

The record has a trace ID when the score report has one. TraceBench does not set a span ID because
an assertion can evaluate evidence across several spans, and the score report does not define one
canonical evaluated span. The exporter does not add a timestamp because the score report does not
record an evaluation timestamp. OTel consumers can assign ingestion time, but that is not the
evaluation time.

The exporter omits suite IDs, case IDs, assertion IDs, messages, evidence, span attributes, and
arbitrary report fields. The output has no event body. This reduces disclosure and keeps evaluation
names at the assertion-type level. The exporter rejects unknown assertion types and invalid status
values.

The `gen_ai.evaluation.result` semantic convention is in development. OTel backends can change
their supported fields. This export is an interoperability aid. It does not run an evaluator, send
telemetry, or prove that an OTel backend ingested the file.
