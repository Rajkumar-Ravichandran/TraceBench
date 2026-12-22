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
keeps their turn IDs. It reports each provider verdict and counts outcomes that reached `pass`
after one or more `needs_revision` checks. It counts failed and interrupted evaluation events
separately because those events do not provide a verdict.

The report omits evaluator feedback and task content. Keep the source event file private because
it can contain feedback and other session data. The output records provider verdicts. It does not
prove that an evaluator was independent, check the agent's files, or rerun the task. It does not
turn an unfinished evaluation into a pass.

The included event file is synthetic. It has one outcome that passes after revision and one
interrupted evaluation. No API call is needed to test the importer.

See the [OpenAI outcome evaluation guide](https://developers.openai.com/api/docs/guides/agents-api/sessions/outcomes)
for the API event flow and verdict lifecycle.
