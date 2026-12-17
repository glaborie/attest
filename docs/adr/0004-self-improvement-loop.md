# ADR 0004: Self-improvement loop through lessons, tools and skills

Status: accepted (2026-12-17)

## Context

Attest is both a working evidence engine and a public demonstration of engineering judgment. During
the M0 build, several non-obvious findings appeared (an out-of-scope vendored pack, a ledger
verification gap, partial-rule status semantics, premature QA numbers, effective-date boundaries,
integration gated on a missing secret). Left in PR descriptions, those lessons get lost and the same
mistakes recur across sessions and across parallel agents.

## Decision

Three layers, each with an owner and a place in the repo:

1. **Lessons ledger.** `lessons/lessons.jsonl` is append-only; one JSON object per non-obvious
   finding with `trigger`, `lesson`, and `change` (the durable fix). `tools/lessons.py` assigns ids,
   validates the schema, renders `LESSONS.md` and fails CI when the markdown is stale. A lesson
   without a durable change is rejected.
2. **Tools.** A manual step performed twice becomes a tested script under `tools/` (`validate.py`,
   `lessons.py`). Tools are standard-library first, network-free by default, and called from CI and
   `make check`.
3. **Skills.** A procedure performed correctly twice becomes `skills/<name>/SKILL.md` with
   frontmatter (`name`, `description`), hard rules and a numbered procedure, usable by any coding
   agent harness. `skills/README.md` records the promotion rule and the list.

Cadence: every PR records a lesson or explains why there is none (PR template checkbox); Friday
and each milestone the team reviews `LESSONS.md` and promotes recurring lessons into tools or
skills. The review is noted in the milestone issue.

## Consequences

- Knowledge survives sessions, agents and orchestrator threads because it lives in the repo, not in
  chat history.
- CI enforces that lessons stay valid and `LESSONS.md` matches the ledger.
- Skills are updated in the same PR that changes the procedure they describe; stale skills count as
  documentation bugs.
- The repo shows evidence of learning over time, visible to reviewers through `LESSONS.md` history.
