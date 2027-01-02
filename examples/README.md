# Example files

- `suite.json`: versioned deterministic assertions keyed by stable `tracebench.case_id` values.
- `context-budget-suite.json`: a per-case input-token budget combined with approval and forbidden-tool checks. On the synthetic pair, the candidate meets the token budget but still fails the workflow checks.
- `context-benchmark.json`: seven synthetic workloads for the `context-benchmark` command. It covers policy and status lookups, prompt-injection filtering, repeated incident logs, structured inventory output, Unicode responses, and a case where compaction adds a tool call for only a small reduction in output bytes. It demonstrates exact text evidence and JSON value retention and loss. It does not measure model answer quality.
- `baseline.otlp.json`: valid four-case OTLP JSON export; all assertions pass.
- `candidate.otlp.json`: same case set with intentional workflow regressions, including a repeated document fetch that exceeds the per-tool call limit; the CI gate should fail it.
- `memory-correction-suite.json` and its paired traces: a synthetic explicit preference correction followed by recall, with a stale-recall regression.
- `mlflow-issue-diff/before.json` and `after.json`: synthetic MLflow issue snapshots for the local lifecycle-diff command.
- `review-quality/axis-benchmark.json` and `axis-results.json`: synthetic standards and specification findings. The fixture includes a finding with the correct source location and category on the wrong axis; the scorer counts it as a false positive and keeps the labelled defect missed.

All identifiers, emails, bearer values, spans, and tool arguments are synthetic. The apparent credentials are planted specifically to demonstrate report redaction.

The traces also contain synthetic `gen_ai.usage.input_tokens` attributes. The baseline reports 31,600 input tokens across four cases. The candidate reports 23,000, a 27.22% decrease, while its workflow assertions fail. These values demonstrate the comparison and context-budget reports only. They are not results from a live model or from a context-compression plugin.
