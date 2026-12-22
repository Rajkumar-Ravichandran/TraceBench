# TraceBench Codex plugin

This plugin adds one skill for local trace validation and deterministic benchmark workflows. The skill uses the TraceBench CLI already installed in the active environment. The plugin does not bundle the CLI, configure an MCP server, call a model, or send trace data to a service.

## Install from the TraceBench marketplace

```sh
codex plugin marketplace add Rajkumar-Ravichandran/TraceBench --ref main
codex plugin add tracebench@tracebench
```

Start a new Codex session after installation. From a local checkout, use the workspace marketplace at `.agents/plugins/marketplace.json` to test the bundle.

## Requirements and limits

- Python 3.13 or newer for TraceBench.
- TraceBench installed in the environment that runs the skill.
- Saved OTLP JSON exports or benchmark files supplied by the user.
- No model API key or network service.

The skill guides commands and report interpretation. It does not capture live traces or prove semantic correctness, privacy, production safety, or provider billing.
