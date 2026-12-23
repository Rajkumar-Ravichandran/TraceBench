# Roller bench report (discover)

[Valen-Team/Roller](https://github.com/Valen-Team/Roller) aggregates graded benchmark samples into `roller.bench_report/v1` JSON (`roller bench report RUN_DIR --format json`). TraceBench imports a **portable single-model rollup** via `roller-bench-discover-import` (no `roller collect` in CI).

```bash
tracebench roller-bench-discover-import examples/roller/bench-hold-sketch.json \
  --json-out /tmp/roller-bench-discover.json
tracebench discover-ship-gate /tmp/roller-bench-discover.json
# unscored samples → hold
```

Paired Pass^3 harness stats (separate path): [`ROLLER.md`](ROLLER.md) + `harness-import-harbor-paired`. Hub compose: agent-evals-lab [`ROLLER_BENCH_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/ROLLER_BENCH_DISCOVER_COMPOSE.md). Pinned sketch: [`examples/roller/bench-hold-sketch.json`](../examples/roller/bench-hold-sketch.json).