# Agent Learning Kit run.v1 audit

TraceBench can audit the public `agent-learning.run.v1` artifact without installing Agent Learning Kit or sending data to a service. The command supports simulation run-manifest output, task-result output, and live-lane results with `live_lane.per_repeat`.

The output contains aggregate pass, fail, unknown, and quarantine counts. It does not include case IDs, prompts, messages, finding text, evaluation details, transcript paths, or other run content. It checks the reported totals against the result rows. This is an artifact-consistency check. It does not independently evaluate agent quality, verify a source hash, or make a release decision.

## Run the synthetic task-result example

```bash
PYTHONPATH=src python -m tracebench agent-learning-run-import \
  examples/agent-learning/run-v1.json \
  --json-out /tmp/agent-learning-run-audit.json
```

The fixture contains one passing and one failing synthetic case. The audit reports the counts and omits the fixture's message and finding sentinels.

## Run the synthetic run-manifest example

```bash
PYTHONPATH=src python -m tracebench agent-learning-run-import \
  examples/agent-learning/manifest-run-v1.json \
  --json-out /tmp/agent-learning-manifest-audit.json \
  --require-pass
```

This fixture represents the CLI run-manifest envelope. Its result rows use `metadata.status`, and its summary includes `case_count` and `evaluation_passed`. It has no `exit_code`, row-level `passed` field, or task-result `passed_count` and `failed_count` fields. TraceBench accepts a missing `exit_code` and checks it when present. A row with no usable case status is reported as unknown. TraceBench does not copy status text into the audit.

To use a passing run as a local or CI gate, add `--require-pass`. The command writes the audit, then exits `1` if the status or counts do not show a consistent pass. Invalid input exits `2`.

```bash
PYTHONPATH=src python -m tracebench agent-learning-run-import \
  artifacts/run.json \
  --json-out output/run-audit.json \
  --require-pass
```

## Run the live-lane example

```bash
PYTHONPATH=src python -m tracebench agent-learning-run-import \
  examples/agent-learning/live-run-v1.json \
  --json-out /tmp/agent-learning-live-audit.json
```

This fixture checks repeat totals, verdict agreement, and quarantined-repeat totals. TraceBench does not infer why a run was unstable or why a repeat was quarantined.

## Source format and limits

Agent Learning Kit uses the same `agent-learning.run.v1` kind for simulation output and live-lane evidence. Simulation run-manifest output has a `status`, `summary`, and `report.results`. Case rows can expose status in `metadata.status`. Some task-result artifacts also have row-level `passed` values and summary `passed_count` and `failed_count` fields. A live-lane artifact has `live_lane` and an aggregate `summary.verdict`. TraceBench recognizes these shapes and reports unknown row outcomes when the artifact has no usable per-case status. It checks envelope consistency. It does not independently verify the producer's execution or evaluation.

The audit is based on the public Agent Learning Kit artifact and CLI documentation:

- [Agent Learning Kit artifact reference](https://github.com/future-agi/agent-learning-kit/blob/main/docs/reference/artifacts.md)
- [Agent Learning Kit CLI reference](https://docs.futureagi.com/docs/agent-learning-kit/reference/cli)
- [TraceBench simulation-report audit](AGENT_LEARNING_SIMULATION_REPORT.md)

The fixtures are synthetic. They do not demonstrate evaluation quality or live-agent behavior.
