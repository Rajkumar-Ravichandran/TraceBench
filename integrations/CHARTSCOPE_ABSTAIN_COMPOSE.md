# ChartScope abstain → discover → ship gate

[gemma-chart-reliability-benchmark](https://github.com/Rajkumar-Ravichandran/gemma-chart-reliability-benchmark) scores chart **unanswerable** controls. Answering anyway is a **false success**, packaged in the same portable abstain schema as [ds-decision-agents](https://github.com/Rajkumar-Ravichandran/ds-decision-agents) ([`ABSTAIN_DISCOVER.md`](ABSTAIN_DISCOVER.md)).

## Compose script (ChartScope repo)

```bash
git clone --sparse https://github.com/Rajkumar-Ravichandran/TraceBench
# or set TRACEBENCH_ROOT to a full checkout

python scripts/compose_abstain_discover_stack.py \
  --rows examples/abstain/chart-rows-sketch.json \
  --run-id chartscope-abstain-sketch \
  --out-dir output/abstain-compose \
  --tracebench-import
```

Artifacts: `abstain-portable.json` → `abstain-discover-import` → [`discover-ship-gate`](DISCOVER_SHIP_COMPOSE.md).

The checked-in chart sketch includes one false success; expect **hold** on `discover-ship-gate` (same as ds-decision abstain sketch).

## Pinned portable sketch

[`examples/abstain/chartscope-gemma-sketch.json`](../examples/abstain/chartscope-gemma-sketch.json) — reproduced from ChartScope [`chart-rows-sketch.json`](https://github.com/Rajkumar-Ravichandran/gemma-chart-reliability-benchmark/blob/main/examples/abstain/chart-rows-sketch.json) via `build_abstain_discover_summary.py`.

```bash
tracebench abstain-discover-import examples/abstain/chartscope-gemma-sketch.json \
  --json-out /tmp/chart-abstain-discover.json
tracebench discover-ship-gate /tmp/chart-abstain-discover.json
```

CI in ChartScope: `.github/workflows/chartscope-abstain-compose.yml`. Hub manifest case **`chartscope-abstain`**: [`DISCOVER_SHIP_MANIFEST_INDEX.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/DISCOVER_SHIP_MANIFEST_INDEX.md). Gate: [`portfolio_goal_verify.sh`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/scripts/portfolio_goal_verify.sh).