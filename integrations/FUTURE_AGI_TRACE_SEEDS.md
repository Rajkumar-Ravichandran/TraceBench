# Future AGI trace regression seeds

Future AGI's CLI can export stored traces as JSON Lines. Each row represents one trace and one
selected span. Its documented fields are `trace_id`, `trace_name`, `span_name`, `input`, `output`,
`status`, `latency_ms`, and `model`.

TraceBench turns those rows into a local review artifact. It does not connect to Future AGI and does
not need its SDK or credentials.

## Export and import

Export a small set of traces. The source file can contain real application data.

```bash
fagi trace export "$TRACE_ID_1" "$TRACE_ID_2" --project-id "$PROJECT_ID" \
  -o jsonl > regressions.jsonl
tracebench futureagi-trace-seed regressions.jsonl \
  --json-out output/futureagi-seeds.json
```

The default artifact contains content digests and operational metadata. It omits raw inputs and
outputs. To include them for local review, add `--include-content`. Treat both source files and
content-bearing artifacts as private. The flag does not redact data.

## What the output means

Each row becomes a case with a stable local ID, trace metadata, input and output SHA-256 digests,
and these review states:

- `review_status: needs_human_review`
- `oracle_status: not_approved`

With `--include-content`, the selected span's output is called `candidate_expected_output`. This
name marks it as a proposal. A recorded answer is not proof of correctness. A reviewer must inspect
the input and output, define the expected behavior, and approve an oracle before using the case as
a regression target.

This export is flat. It does not preserve parent-child span structure, tool calls, or other spans.
The importer does not create an evaluation suite, assign a score, or declare an agent safe. Use
TraceBench's trace adapters when you need span-level behavior checks.

## Validation rules

The importer accepts a JSON object, an array of objects, or JSON Lines. It rejects duplicate JSON
keys, missing documented fields, invalid metadata types, negative or non-finite latency, and more
than 10,000 rows. The source file is not changed.
