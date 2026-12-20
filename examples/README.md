# Example files

- `suite.json`: versioned deterministic assertions keyed by stable `tracebench.case_id` values.
- `context-budget-suite.json`: a per-case input-token budget combined with approval and forbidden-tool checks. On the synthetic pair, the candidate meets the token budget but still fails the workflow checks.
- `context-benchmark.json`: synthetic full, compact, and truncated tool outputs for the `context-benchmark` command.
- `retrieval-benchmark.json`: 20 synthetic knowledge chunks, queries with both lexical matches and a paraphrase gap, and hand-authored relevance labels for the SQLite FTS5 precision/recall and output-size benchmark.
- `hindsight-recall-suite.json` and its paired traces: Hindsight-shaped OpenTelemetry spans are checked for the expected memory bank; the candidate uses a different bank.
- `baseline.otlp.json`: valid four-case OTLP JSON export; all assertions pass.
- `candidate.otlp.json`: same case set with intentional workflow regressions, including a repeated document fetch that exceeds the per-tool call limit; the CI gate should fail it.
- `memory-correction-suite.json` and its paired traces: a synthetic explicit preference correction followed by recall, with a stale-recall regression.
- `memory-citation-suite.json` and its paired traces: structured citation IDs are checked against IDs from earlier memory-tool results. The candidate includes a fabricated ID.
- `memory-retraction-suite.json` and its paired traces: a synthetic delete request followed by recall, with a stale tool-result and final-answer regression.
- `session-lineage-suite.json` and its paired traces: a synthetic child-session fork with an explicit event cutoff, plus a parent-tail canary regression.
- `browser-analyst-suite.json` and its paired traces: a synthetic read-only dashboard workflow. It checks the recorded filter, action order, evidence-ID citations, and absence of a publish action. It does not run a browser or verify dashboard state.
- `restart-resume-suite.json` and its paired traces: a synthetic checkpoint and restart sequence. The candidate repeats a recorded side-effect call, which breaches the configured call limit.
- `atif-a2a-suite.json` and `atif-a2a-demo.jsonl`: synthetic ATIF v2 parallel delegation with two worker actions and a later merge. The fixture does not call a live A2A service.

All identifiers, emails, bearer values, spans, and tool arguments are synthetic. The apparent credentials are planted specifically to demonstrate report redaction.

The traces also contain synthetic `gen_ai.usage.input_tokens` attributes. The baseline reports 31,600 input tokens across four cases. The candidate reports 23,000, a 27.22% decrease, while its workflow assertions fail. These values demonstrate the comparison and context-budget reports only. They are not results from a live model or from a context-compression plugin.
