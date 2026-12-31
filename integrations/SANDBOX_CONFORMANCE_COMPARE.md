# Compare sandbox conformance runs

Use `sandbox-conformance-compare` to compare two producer-reported results from the same
sandbox, profile, specification, and corpus version:

```bash
tracebench sandbox-conformance-compare \
  --baseline examples/sandbox-conformance/baseline-sketch.json \
  --candidate examples/sandbox-conformance/candidate-sketch.json \
  --json-out /tmp/sandbox-comparison.json
```

The command writes a JSON report and exits `1` when the candidate has a blocking result or no
contained contract, either run has incomplete corpus coverage, contract IDs changed, or a shared
contract definition changed.
It exits `0` only when both runs are complete, their contract scope and definitions match, and the
candidate has no blocking result. A version change is expected. Added and removed contract IDs
appear in the report, but they fail the comparison because they do not form a paired result.

The report lists changed results, transitions from non-blocking to blocking results, and
transitions from blocking to non-blocking results. It does not claim that a candidate regression
was caused by the version change. TraceBench compares the supplied results. It does not run the
sandbox or verify the producer's probes. The bundled files are synthetic sketches, not measured
sandbox data.
