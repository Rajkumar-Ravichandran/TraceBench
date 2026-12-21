# FreeHand session budget report

[Microsoft FreeHand](https://github.com/microsoft/FreeHand) is a local agent harness. Its session directory includes `.state/meta.json` with reported token, cost, duration, and status fields. Its `log/journal.jsonl` records event kinds. The benchmark guide says that session transcripts and logs can contain task data and command output, so keep them private.

TraceBench reads those two files locally. It reports usage and journal event counts. It can check limits for input tokens, output tokens, cost, elapsed time, and tool calls:

```bash
tracebench freehand-session-report /path/to/freehand-session \
  --max-input-tokens 50000 \
  --max-cost-usd 1.00 \
  --max-elapsed-seconds 600 \
  --json-out output/freehand-session.json \
  --html-out output/freehand-session.html
```

The report does not include prompts, replies, shell arguments, tool outputs, file paths, or session IDs. It does not prove that a task result is correct or safe. A cost limit is not evaluable when FreeHand marks cost as unknown. A limit failure or missing measurement returns exit code `1`. Invalid input returns `2`.

Try the deterministic synthetic example without a FreeHand install, model, API key, or network access:

```bash
tracebench freehand-session-report examples/freehand-session-demo \
  --max-input-tokens 1000 \
  --max-cost-usd 0.01 \
  --max-elapsed-seconds 30 \
  --json-out output/freehand-session-demo.json \
  --html-out output/freehand-session-demo.html
```

The example is synthetic. The import uses the public session metadata and journal fields documented by FreeHand. TraceBench does not run FreeHand or a model.
