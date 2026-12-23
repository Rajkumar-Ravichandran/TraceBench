# Tencent AICGSecEval scan discover (portable rollup)

Trend slice for [Tencent/AICGSecEval](https://github.com/Tencent/AICGSecEval) hybrid **scan output** distill → portable `aicgseceval.scan_report/v1` → TraceBench **`aicgseceval-discover-import`** → **`discover-ship-gate`**.

Live Docker codegen agents stay out of CI; distill `*_output.json` rows (`image_status_check`, `test_case_check`) offline.

Pinned hold sketch: [`examples/aicgseceval/hold-sketch.json`](../examples/aicgseceval/hold-sketch.json). Hub compose: [`AICGSECEVAL_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/AICGSECEVAL_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench aicgseceval-discover-import \
  examples/aicgseceval/hold-sketch.json --json-out /tmp/aicgseceval-discover.json
```