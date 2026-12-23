# LangExtract grounded extraction rollups (discover)

[google/langextract](https://github.com/google/langextract) (~40k★, Google’s 2025 structured extraction library) runs `lx.extract` with few-shot schemas and source grounding. TraceBench does **not** call Gemini/Ollama in CI. It imports a **portable chunk rollup** (per-chunk `alignment_ok`, extraction counts) via `langextract-discover-import`.

| LangExtract | TraceBench portable |
|-------------|---------------------|
| Chunk passes with grounding | `alignment_ok: true` |
| Prompt-alignment / grounding failures | `alignment_ok: false` + `failure_reason` |
| Long-document parallel passes | summarized per `chunk_id` |

## Workflow

```bash
python -m pip install -e .
tracebench langextract-discover-import examples/langextract/run-summary-sketch.json \
  --json-out /tmp/langextract-discover.json
tracebench discover-ship-gate /tmp/langextract-discover.json
# pinned sketch → hold (2/3 chunks failed alignment)
```

Hub compose (row builder parity): agent-evals-lab [`LANGEXTRACT_COMPOSE.md`](https://github.com/Rajkumar-Ravichandran/agent-evals-lab/blob/main/integrations/LANGEXTRACT_COMPOSE.md). Pinned sketch: [`examples/langextract/run-summary-sketch.json`](../examples/langextract/run-summary-sketch.json).

Ledger: `github-portfolio/TREND_LEDGER.jsonl`.