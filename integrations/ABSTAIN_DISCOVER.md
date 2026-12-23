# Abstain discover import

Causal and A/B simulators in [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) grade **ship / hold / abstain** with known truth. The same **false_success** discipline applies to TraceBench [evidence-ledgers](EVIDENCE_LEDGERS.md) on GUI trajectories.

TraceBench imports a **portable per-case abstain rollup** (no simulators in CI) via `abstain-discover-import`.

## Portable shape (schema_version 1)

- `run_id`, `agent_label`
- `summary`: `total_cases`, `false_successes` (count of cases that answered when `should_abstain` was true)
- `case_results[]`: `case_id`, `success`, `should_abstain`, `abstained`, optional `failure_reason`

`success` must be `false` exactly when `should_abstain and not abstained`.

Row builders: ds-decision [`eval/build_abstain_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/ds-decision-agents/blob/main/eval/build_abstain_discover_summary.py); ChartScope [`scripts/build_abstain_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/gemma-chart-reliability-benchmark/blob/main/scripts/build_abstain_discover_summary.py).

Sketches: ds-decision [`summary-sketch.json`](../examples/abstain/summary-sketch.json); ChartScope [`chartscope-gemma-sketch.json`](../examples/abstain/chartscope-gemma-sketch.json) ([`CHARTSCOPE_ABSTAIN_COMPOSE.md`](CHARTSCOPE_ABSTAIN_COMPOSE.md)).

## CLI

```bash
tracebench abstain-discover-import examples/abstain/summary-sketch.json \
  --json-out /tmp/abstain-discover.json
```

## Portfolio pairing

| Layer | Doc |
|-------|-----|
| Gate report (non-discover) | ds-decision `abstain_portfolio_export` — [`ABSTAIN_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/ds-decision-agents/blob/main/docs/integrations/ABSTAIN_COMPOSE.md) |
| Harness discover stack | [`TRACE_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/ds-decision-agents/blob/main/docs/integrations/TRACE_DISCOVER_COMPOSE.md) |
| Chart abstain | gemma [`ABSTAIN_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/gemma-chart-reliability-benchmark/blob/main/docs/integrations/ABSTAIN_COMPOSE.md) |

Index: [`examples/portable-discover/README.md`](../examples/portable-discover/README.md).