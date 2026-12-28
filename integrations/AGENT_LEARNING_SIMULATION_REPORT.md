# Agent Learning Kit SimulationReport audit

Agent Learning Kit exposes a Python `SimulationReport` model with the native `futureagi.simulation-report.v1` schema. TraceBench can audit JSON exported from this model. It checks the report and artifact-manifest SHA-256 hashes, validates the execution statuses, and writes a status-only audit.

The audit omits personas, case IDs, transcripts, artifact details, and failure messages. It reports whether every case completed. It does not score agent quality, interpret evaluations, or create a release decision. Its output is not a RELAI discover audit and cannot be passed to `discover-ship-gate`.

## Export a report

Save the model as JSON with its native hash fields:

```python
from pathlib import Path

Path("simulation-report.json").write_text(
    report.model_dump_json(indent=2, exclude_none=True) + "\n",
    encoding="utf-8",
)
```

Run the local importer:

```bash
PYTHONPATH=src python -m tracebench agent-learning-report-import \
  simulation-report.json --json-out output/agent-learning-audit.json
```

The checked-in example is synthetic and includes one completed case and one timeout:

```bash
PYTHONPATH=src python -m tracebench agent-learning-report-import \
  examples/agent-learning/simulation-report.json \
  --json-out /tmp/agent-learning-audit.json
```

This importer targets the Python runtime `SimulationReport` model. The separate public CLI artifact kind `agent-learning.run.v1` has a different shape and is not accepted by this command. TraceBench does not install Agent Learning Kit or contact a provider.
