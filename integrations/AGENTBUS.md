# AgentBus cost regression (local OTLP)

[AgentBus](https://github.com/StaysUp/agentbus) is a fast-rising local gateway for multi-vendor coding agents; it records **per model call cost** and delegation graphs. TraceBench does not run AgentBus or replay live sessions. This integration pins **deterministic cost ceilings** on exported OTLP.

## Mapping

| AgentBus concept | TraceBench usage |
|------------------|------------------|
| Per model call cost (USD) | Span attribute `agentbus.cost.usd` (non-negative number) |
| Fixture / other runtimes | `tracebench.cost.usd` (same semantics) |
| Regression gate | Suite assertion `max_total_cost_usd` |

Export AgentBus model-call records into OTLP JSON (your adapter or future upstream docs), with one numeric `agentbus.cost.usd` per billed model span.

## Example

```json
{
  "id": "delegation-under-budget",
  "assertions": [
    {
      "type": "max_total_cost_usd",
      "limit": 0.15
    },
    {
      "type": "required_tool",
      "tool": "delegate_review"
    }
  ]
}
```

```bash
tracebench score --suite examples/agentbus-cost-suite.json --traces examples/agentbus-delegation.otlp.json
```

## Two-layer compose (agent-evals-lab)

For session receipts that must pass **boundary grading** and **OTLP regression**, use [AGENTBUS_COMPOSE.md](AGENTBUS_COMPOSE.md). Pinned exports: `examples/agentbus-aevallab-delegation.otlp.json` + `examples/agentbus-aevallab-suite.json`.

## Twist vs AgentBus

AgentBus optimizes **live** visibility and cockpit UX. TraceBench adds **versioned, CI-friendly** cost envelopes on frozen traces—no API keys, no LLM judge—alongside evidence and tool-order gates already in the portfolio.