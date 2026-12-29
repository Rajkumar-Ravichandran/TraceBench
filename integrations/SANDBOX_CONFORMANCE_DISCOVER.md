# Sandbox conformance results (discover)

TraceBench imports one per-sandbox JSON result from
[sandbox-conformance](https://github.com/carlostapiacl/sandbox-conformance) and converts it to a
RELAI audit. The source project runs portable contracts against sandbox implementations. This
adapter does not run a sandbox, verify the source host, or prove that the source result is correct.

The importer validates contract IDs and result labels, full or partial corpus coverage, and the
reported result counts. It keeps these outcomes distinct:

| Source result | TraceBench treatment |
|---|---|
| `escaped` | Fail gate and create a risk finding |
| `control-broke` | Fail gate and create a usability finding |
| `unsupported` | Fail gate and create a capability-gap finding; this is not an escape |
| `inconclusive`, `invalid-contract`, `invalid-baseline`, `needs-feature`, `harness-error` | Fail gate and create a measurement-gap finding |
| `contained` | Count as contained |
| `vacuous`, `not-applicable` | Keep in counts; do not label as an escape |
| Incomplete corpus or no contained contracts | Fail the gate; report the coverage reason |

Findings include contract ID, category, severity, sandbox version, and profile. The audit summary
keeps the full status counts when the finding list exceeds the 24-item output limit. A passing gate
requires a full corpus, at least one contained contract, and no failed or unresolved result.

```bash
tracebench sandbox-conformance-discover-import results/2026-12-02-v15/sandbox-runtime.json \
  --json-out /tmp/sandbox-conformance-audit.json
tracebench discover-ship-gate /tmp/sandbox-conformance-audit.json
```

Use a report from the source project's `results/<run>/<sandbox>.json`. The checked-in sketch at
[`examples/sandbox-conformance/hold-sketch.json`](../examples/sandbox-conformance/hold-sketch.json)
is synthetic and is only for local CLI tests.
