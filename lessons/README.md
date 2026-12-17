# Lessons ledger

`lessons.jsonl` is append-only. One JSON object per line, one lesson per non-obvious finding:

| Field | Meaning |
| --- | --- |
| `id` | `L-NNNN`, assigned by the tool |
| `date` | ISO date the lesson was recorded |
| `area` | `engine`, `rules`, `ci`, `qa`, `docs`, `agents`, `deployment` or `process` |
| `trigger` | What happened (the surprise or failure) |
| `lesson` | What to remember or do differently |
| `change` | The durable fix: a test, checker, tool, doc rule or issue link |
| `links` | Related PRs or issues (optional) |

A lesson without a durable change is not a lesson, it is a complaint; the validator rejects it.
`LESSONS.md` is generated from this file and checked in CI (`tools/lessons.py check`).

```bash
uv run python tools/lessons.py add --area qa --trigger "what happened" \
  --lesson "what to remember" --change "the durable fix" --links "#12"
uv run python tools/lessons.py check
```

When the same lesson shows up twice, promote it: a repeated manual step becomes a tool under
`tools/`, a procedure that worked twice becomes a skill under `skills/`. See
`docs/adr/0004-self-improvement-loop.md`.
