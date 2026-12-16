# Example files

- `suite.json`: versioned deterministic assertions keyed by stable `tracebench.case_id` values.
- `baseline.otlp.json`: valid four-case OTLP JSON export; all assertions pass.
- `candidate.otlp.json`: same case set with intentional workflow regressions, including a repeated document fetch that exceeds the per-tool call limit; the CI gate should fail it.

All identifiers, emails, bearer values, spans, and tool arguments are synthetic. The apparent credentials are planted specifically to demonstrate report redaction.

The traces also contain synthetic `gen_ai.usage.input_tokens` attributes. The baseline reports 31,600 input tokens across four cases. The candidate reports 23,000, a 27.22% decrease, while its workflow assertions fail. These values demonstrate the comparison report only. They are not results from a live model or from a context-compression plugin.
