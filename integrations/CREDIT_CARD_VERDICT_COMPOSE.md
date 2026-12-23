# Credit-Card Verdict → discover → ship gate

[Credit-Card-Tracker-App](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App) rolls ArtJack Verdict-shaped findings into portable summaries for TraceBench [`verdict-discover-import`](VERDICT.md).

## Compose script (Credit-Card repo)

```bash
python scripts/compose_verdict_discover_stack.py \
  --rows examples/verdict/finding-rows-sketch.json \
  --run-id credit-card-verdict-sketch \
  --out-dir output/verdict-compose \
  --tracebench-import
```

## Pinned portable sketch

[`examples/verdict/credit-card-sketch.json`](../examples/verdict/credit-card-sketch.json) — from `finding-rows-sketch.json` via [`build_verdict_discover_summary.py`](https://github.com/Rajkumar-Ravichandran/Credit-Card-Tracker-App/blob/main/scripts/build_verdict_discover_summary.py). One open A11Y finding → **hold** on [`discover-ship-gate`](DISCOVER_SHIP_COMPOSE.md).

```bash
tracebench verdict-discover-import examples/verdict/credit-card-sketch.json \
  --json-out /tmp/cc-verdict-discover.json
tracebench discover-ship-gate /tmp/cc-verdict-discover.json
```

CI: Credit-Card `.github/workflows/verdict-discover-compose.yml`.