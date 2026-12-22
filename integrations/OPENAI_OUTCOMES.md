# OpenAI Agents API outcome evaluations

The OpenAI Agents API can ask a separate evaluator to check whether an agent met a stated
outcome. A `needs_revision` verdict can lead to another turn and another check. TraceBench can
summarize saved evaluation events from that loop without an API key.

## Run a local summary

Save the JSON event objects from the session stream as one object per line. Then run:

```bash
tracebench openai-outcomes session-events.jsonl
tracebench openai-outcomes session-events.jsonl --json-out output/outcome-summary.json
```

The importer groups checks by `session_id` and `outcome_id`, orders them by `iteration`, and
keeps each attempt's status and turn ID. Session-less events stay separate because their session
cannot be inferred safely. It reports each provider verdict and counts outcomes that reached
`pass` after one or more `needs_revision` checks. Failed and interrupted attempts stay with their
outcome and make it incomplete when they are the last recorded attempt.

Use `--fail-on-incomplete` to return a non-zero exit code when any outcome ends with a failed or
interrupted evaluation. Without this option, the command summarizes the events and exits
successfully, even when some outcomes are incomplete.

The report omits evaluator feedback, error text, and task content. Keep the source event file
private because it can contain this information. The output records provider verdicts. It does not
prove that an evaluator was independent, check the agent's files, or rerun the task. It does not
turn an unfinished evaluation into a pass.

The included event file is synthetic. It has one outcome that passes after revision and one
interrupted evaluation. No API call is needed to test the importer.

See the [OpenAI outcome evaluation guide](https://developers.openai.com/api/docs/guides/agents-api/sessions/outcomes)
for the API event flow and verdict lifecycle.
