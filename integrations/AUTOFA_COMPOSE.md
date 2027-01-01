# AutoFA discover compose (KGA tier-1 → failure cards)

[NVIDIA AutoFA](https://github.com/NVIDIA/AutoFA) mines agent eval traces with LLM-assisted discovery. The portfolio **does not** run AutoFA in CI. Instead, deterministic tier-1 failures become **portable failure cards** TraceBench already imports.

## Flow

```mermaid
flowchart LR
  M[skillevaluator tier-1 matrix]
  R[discover rows JSON]
  A[build_autofa_discover_export.py]
  I[autofa-discover-import]
  M --> R --> A --> I
```

| Step | Location |
|------|----------|
| Tier-1 validate | Run the KGA tier-1 matrix locally with [`run_skillevaluator_tier1_matrix.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/run_skillevaluator_tier1_matrix.py). |
| Rows rollup | [`run_skillevaluator_tier1_matrix.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/run_skillevaluator_tier1_matrix.py) |
| AutoFA export | [`build_autofa_discover_export.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/build_autofa_discover_export.py) |
| RELAI discover | `tracebench autofa-discover-import` ([`autofa_discover_import.py`](../src/tracebench/autofa_discover_import.py)) |
| Ship gate | KGA [`compose_tier1_discover_stack.py`](https://github.com/Rajkumar-Ravichandran/knowledge-graph-data-agent/blob/main/eval/compose_tier1_discover_stack.py) → **`discover-ship-gate`** (failure cards → **abstain_review**) |

Pinned sketch (one failed skill row): [`examples/autofa/kga-skillevaluator-tier1-sketch.json`](../examples/autofa/kga-skillevaluator-tier1-sketch.json).

```bash
tracebench autofa-discover-import examples/autofa/kga-skillevaluator-tier1-sketch.json \
  --json-out /tmp/kga-autofa-discover.json
```

Pair with [`SKILLEVALUATOR_DISCOVER.md`](SKILLEVALUATOR_DISCOVER.md) on the same rows when you want both the skill rollup gate and AutoFA-shaped cards for drafting detectors.

Local KGA gate: `make autofa-compose` (requires `../TraceBench`).
