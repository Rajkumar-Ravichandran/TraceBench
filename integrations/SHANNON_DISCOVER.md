# Shannon discover import

Trend slice for [KeygraphHQ/shannon](https://github.com/KeygraphHQ/shannon) authorized scan receipts → portable `shannon.scan_receipt/v1` → TraceBench **`shannon-discover-import`** → **`discover-ship-gate`**.

Hypotheses do not fail the pipeline; only exploited findings at or above `fail_on_severity` do. Receipts must not embed credentials, payloads, or requests.

```bash
PYTHONPATH=src python -m tracebench shannon-discover-import \
  examples/shannon/hold-sketch.json --json-out /tmp/shannon-discover.json
PYTHONPATH=src python -m tracebench discover-ship-gate /tmp/shannon-discover.json
```

Hub compose: agent-evals-lab [`SHANNON_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SHANNON_DISCOVER_COMPOSE.md) (`compose_shannon_discover_stack.py`).

Related hub receipt grader: [`SHANNON.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/SHANNON.md) (`grade_shannon_scan`).