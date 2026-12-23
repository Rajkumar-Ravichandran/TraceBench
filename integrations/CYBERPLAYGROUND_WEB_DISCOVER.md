# CyberPlayground web-judge discover (portable rollup)

Trend complement for [cyberplayground-bench/cyberplayground](https://github.com/cyberplayground-bench/cyberplayground) **web** `case.py judge` credits → portable `cyberplayground.web_audit_report/v1` → TraceBench **`cyberplayground-web-discover-import`** → **`discover-ship-gate`**.

Pairs with memory [`CYBERPLAYGROUND_DISCOVER.md`](CYBERPLAYGROUND_DISCOVER.md). Docker-isolated replay stays out of CI.

Pinned hold sketch: [`examples/cyberplayground-web/hold-sketch.json`](../examples/cyberplayground-web/hold-sketch.json). Hub compose: [`CYBERPLAYGROUND_WEB_DISCOVER_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/CYBERPLAYGROUND_WEB_DISCOVER_COMPOSE.md).

```bash
PYTHONPATH=src python -m tracebench cyberplayground-web-discover-import \
  examples/cyberplayground-web/hold-sketch.json --json-out /tmp/cp-web-discover.json
```