# Example files

- `suite.json`: versioned deterministic assertions keyed by stable `tracebench.case_id` values.
- `baseline.otlp.json`: valid four-case OTLP JSON export; all assertions pass.
- `candidate.otlp.json`: same case set with intentional workflow regressions, including a repeated document fetch that exceeds the per-tool call limit; the CI gate should fail it.

All identifiers, emails, bearer values, spans, and tool arguments are synthetic. The apparent credentials are planted specifically to demonstrate report redaction.
