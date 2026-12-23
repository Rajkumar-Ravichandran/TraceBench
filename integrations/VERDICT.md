# Verdict discover import

[ArtJack/verdict](https://github.com/ArtJack/verdict) (~116★+, Dec 2025) is a QA agent that measures harness output, hashes cited lines, and files structured findings (`judgment.json` + `findings/<ID>.json`). TraceBench does **not** run Verdict or clone target repos in CI.

It imports a **portable finding rollup** (per-finding `success`, optional severity/priority/classification, optional `verification_test`) into RELAI discover audits via `verdict-discover-import`.

## Portable shape (schema_version 1)

After a delta run, map open release blockers into:

- `run_id`, `project_label`, optional `verdict_version`
- `run_verdict`: `pass` | `fail` | `unknown`
- `summary`: `total_findings`, `open_findings` (count of rows with `success: false`)
- `finding_results[]`: `finding_id`, `success`, optional `status` (`open` | `resolved` | `still_open`), `severity`, `priority`, `failure_classification`, `title`, `verification_test`, `failure_reason`

Sketch: [`examples/verdict/summary-sketch.json`](../examples/verdict/summary-sketch.json). Row builder (Credit-Card SWE slice): [`build_verdict_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App/blob/main/scripts/build_verdict_discover_summary.py) + [`examples/verdict/finding-rows-sketch.json`](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App/blob/main/examples/verdict/finding-rows-sketch.json).

## CLI

```bash
tracebench verdict-discover-import examples/verdict/summary-sketch.json \
  --json-out /tmp/verdict-discover.json
```

## Portfolio pairing

| Layer | Where |
|-------|--------|
| SWE / UI regressions | [Credit-Card-Tracker-App](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App) accessibility + pytest CI |
| Ship/abstain decisions | [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) abstain exports |
| Agent trace evidence | `agent-strace` + TraceBench `context-pr-evidence` |

Hub compose (pricer sketch + CCT credit-card slice): agent-evals-lab [`VERDICT_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/VERDICT_DISCOVER_COMPOSE.md). Pinned pricer sketch: [`examples/verdict/summary-sketch.json`](../examples/verdict/summary-sketch.json) (manifest `verdict-pricer-sketch`).

Compose index: [`examples/portable-discover/README.md`](../examples/portable-discover/README.md).