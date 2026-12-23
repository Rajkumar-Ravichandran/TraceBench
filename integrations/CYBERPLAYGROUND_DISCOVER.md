# CyberPlayground memory-grade discover (portable rollup)

Trend slice for [cyberplayground-bench/cyberplayground](https://github.com/cyberplayground-bench/cyberplayground) memory `tools/grade` **`result.json`** distill → portable `cyberplayground.grade_report/v1` → TraceBench **`cyberplayground-discover-import`** → **`discover-ship-gate`**.

Live Docker sanitizer replay stays out of CI; distill credited/native/recall gaps offline.

Pinned hold sketch: [`examples/cyberplayground/hold-sketch.json`](../examples/cyberplayground/hold-sketch.json). Hub compose: [`CYBERPLAYGROUND_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/CYBERPLAYGROUND_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench cyberplayground-discover-import \
  examples/cyberplayground/hold-sketch.json --json-out /tmp/cyberplayground-discover.json
```