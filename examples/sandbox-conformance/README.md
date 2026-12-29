# Sandbox conformance import example

This synthetic result checks the `sandbox-conformance-discover-import` command. It includes one
contained contract, one escape, and one broken control. It is not a measured sandbox result.

```bash
tracebench sandbox-conformance-discover-import \
  examples/sandbox-conformance/hold-sketch.json \
  --json-out /tmp/sandbox-conformance-audit.json
tracebench discover-ship-gate /tmp/sandbox-conformance-audit.json
```

The importer reads one per-sandbox JSON result from
[sandbox-conformance](https://github.com/carlostapiacl/sandbox-conformance). It checks the result
counts against the contract rows. An incomplete corpus, an escape, a broken control, an unsupported
capability, or an unresolved measurement fails the gate. These outcomes remain distinct. The import
does not verify the source run or execute sandbox probes.
