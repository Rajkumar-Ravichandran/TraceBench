# DeepSeek Harness session logs

DeepSeek Harness stores each session as a header followed by append-only JSONL events. TraceBench reads a local log and converts tool calls into spans. The session ID is the TraceBench case ID. The same `tracebench score` and report commands work after import.

```bash
tracebench score --suite examples/deepseek-harness/demo-suite.json \
  --traces path/to/session.v4.jsonl.zstd \
  --json-out output/dsh-evaluation.json
```

The compressed reader requires Python 3.14+ or `pip install 'tracebench[zstd]'`. Uncompressed `.jsonl` works with the base install.

The reader supports DSH session format version 4. It checks the `session` header, safe non-negative timestamps, contiguous event sequence starting at zero, required event types, and tool call/result pairing. It also checks the native user-role message source, call ID, and turn/step values against each tool call. An unknown event fails unless its DSH event envelope has `ignorable: true`. Tool calls without results remain unresolved with status `UNSET`. A result without an `isError` value also remains `UNSET`. Tool failures use the native tool-result `isError` field.

Reports retain session identity, session format version, seed and parent-session facts, turn/step numbers, tool name, call/result sequence, and the final turn-end reason when present. Reports omit working-directory metadata, prompts, model content, tool arguments, tool output, and opaque tool metadata. The importer does not infer task success from a `completed` turn. TraceBench does not validate the task result.

DSH timestamps have millisecond precision. TraceBench keeps those timestamps at their observed precision. The `ordered_tools` assertion uses the session event sequence to establish strict, non-overlapping order. Other timing assertions use only the recorded timestamps and can be less precise than nanosecond OTLP data.

The included fixture is synthetic. It tests the native event shape, tool timing, error mapping, and payload omission. It is not a real DeepSeek Harness run or a model-quality result.
