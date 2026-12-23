# AgentBus two-layer compose (agent-evals-lab → TraceBench)

[AgentBus](https://github.com/StaysUp/agentbus) exposes **live** cost and delegation in a gateway. The portfolio pins that discipline in CI with two deterministic layers—no cockpit, no API keys.

## Architecture

```mermaid
flowchart LR
  S[agentbus_session_v1 JSON]
  R[grade_bus_receipt]
  E[export_session_to_otlp]
  T[tracebench score]
  S --> R
  R -->|pass| E
  E --> T
```

| Layer | Repo | What it proves |
|-------|------|----------------|
| 1 | [agent-evals-lab](https://github.com/Rajkumar-Ravichandran/agent-evals-lab) | Apply boundary, recording, link/revoke claims on the session receipt |
| 2 | TraceBench | `max_total_cost_usd` on `agentbus.cost.usd` plus `required_tool` on delegation spans |

Micro-units in the receipt sum to `cost_micro`. The OTLP adapter maps each billed call to `agentbus.cost.usd = micro / 1_000_000`.

## Pinned cross-repo fixtures

Generated from `agent-evals-lab/data/fixtures/agentbus_delegation_session.json`:

```bash
tracebench score \
  --suite examples/agentbus-aevallab-suite.json \
  --traces examples/agentbus-aevallab-delegation.otlp.json
```

Hand-maintained narrative fixture (same case id, different trace ids):

```bash
tracebench score \
  --suite examples/agentbus-cost-suite.json \
  --traces examples/agentbus-delegation.otlp.json
```

Both enforce **delegation-under-budget** with a $0.15 ceiling and `delegate_review`.

## When to use which gate

- **Receipt only** — PRs that change AgentBus boundary semantics (Apply, musl refusal, OpenCode access).
- **Compose** — PRs that change cost accounting or delegation graphs destined for OTLP export.
- **TraceBench only** — Frozen trace regressions when you already have OTLP from another exporter.

Regenerate sibling artifacts after changing `aevallab.bus_otlp` (see agent-evals-lab `integrations/AGENTBUS.md`).