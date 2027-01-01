# Future AGI simulation discover import

Future AGI simulation rows can be reduced to a portable `futureagi.sim_rollup/v1` JSON summary. TraceBench validates the scenario counts and gap labels, then converts failed scenarios to a RELAI discover audit.

```bash
PYTHONPATH=src python -m tracebench futureagi-discover-import \
  examples/futureagi/hold-sketch.json --json-out /tmp/futureagi-discover.json
```

The audit keeps the overall pass or fail result and bounded scenario findings. It hashes the run identifier and omits simulation labels, agent labels, scenario IDs, and free-text failure summaries. It does not load Future AGI, verify source traces, or judge the agent. The included sketch is synthetic.

The row builder and data contract are in the [Agent Evals Lab compose guide](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/FUTUREAGI_DISCOVER_COMPOSE.md). Run `tracebench discover-ship-gate` after import to apply the local release policy.
