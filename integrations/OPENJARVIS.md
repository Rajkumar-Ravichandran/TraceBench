# OpenJarvis evaluation results

TraceBench reads OpenJarvis sample-level evaluation JSONL. It does not run OpenJarvis, start a
model, or call an inference endpoint. The input can come from local-model or cloud-model runs.

OpenJarvis writes one JSON object per evaluated sample. Its documented result fields include
`record_id`, `benchmark`, `model`, `backend`, `is_correct`, `latency_seconds`, `prompt_tokens`,
`completion_tokens`, `cost_usd`, and optional energy and throughput measurements. Recent results can
also report `energy_basis` and `energy_method` so an SoC reading is not confused with a GPU reading,
or a modelled estimate with a hardware measurement.

## Run the bundled example

The example contains synthetic data. It does not use model output or hardware readings.

```bash
tracebench validate examples/openjarvis-eval-demo.jsonl
tracebench score \
  --suite examples/openjarvis-eval-suite.json \
  --traces examples/openjarvis-eval-demo.jsonl \
  --json-out output/openjarvis-eval.json \
  --html-out output/openjarvis-eval.html
```

The suite checks the recorded correctness label, latency, token counts, cost, and ANE energy budget.
For a real run, make each suite case ID match one OpenJarvis `record_id`. Keep baseline and
candidate files from the same benchmark and sample set.

## Energy rules

`max_energy_joules` requires both a numeric `limit` and a `basis` string. The basis must match the
row. Optional `method` and `rail` values must also match. Supported rails are `cpu`, `gpu`, `dram`,
`ane`, and `soc`. A missing value, a different basis, or a different method is `not_evaluable`;
TraceBench does not convert or sum hardware rails. Zero rail values are `not_evaluable` because
OpenJarvis uses zero as the default for unavailable rail telemetry. A legacy scalar
`energy_joules` value without `energy_basis` uses the field's documented GPU meaning only when the
row has no newer rail fields or method metadata. The assertion evidence marks that basis as
inferred.

Latency uses the reported `latency_seconds` duration. The trace uses a relative zero start and that
duration as its end. It does not create a wall-clock start time. If latency is absent, latency checks
are `not_evaluable`.

## Privacy and limits

The importer keeps the record ID, benchmark, model, backend, correctness, score, and supported
numeric measurements. It drops `model_answer` and free-text `error` values. Do not place private
information in record IDs or model names because these identifiers appear in local reports.

This adapter reads OpenJarvis sample-level evaluation result JSONL. It does not read OpenJarvis
`QueryTrace` files, summary JSON, or telemetry databases. Energy assertions require OpenJarvis
results with a per-sample scalar or rail field. They do not verify the accuracy of OpenJarvis's
telemetry or energy method.

## Source

- [OpenJarvis evaluation output format](https://github.com/open-jarvis/OpenJarvis/blob/main/docs/user-guide/evaluations.md#output-format)
- [OpenJarvis evaluation trace model](https://open-jarvis.github.io/OpenJarvis/api-reference/openjarvis/evals/core/trace/)
- [OpenJarvis energy-basis and telemetry changes](https://github.com/open-jarvis/OpenJarvis/blob/main/CHANGELOG.md)
