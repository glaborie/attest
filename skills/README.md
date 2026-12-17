# Skills for coding agents

A skill is a short, reusable procedure an agent loads when a matching task appears. Format: one
directory per skill with `SKILL.md` starting in YAML frontmatter (`name`, `description`) followed by
when to use it, hard rules and a numbered procedure. It works with Claude Code, Codex, OpenCode and
any harness that reads `skills/<name>/SKILL.md`.

## Promotion rule

- A procedure that has been performed correctly twice becomes a skill.
- A lesson in `lessons/lessons.jsonl` that keeps recurring is the trigger to write or update one.
- When the procedure changes, update the skill in the same PR as the code. Stale skill text is a bug.

## Current skills

| Skill | Use when |
| --- | --- |
| `attest-compliance-pack` | Producing, explaining or reviewing an Attest evidence pack; adding a checker or mutation |
