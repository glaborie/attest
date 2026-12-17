---
name: attest-compliance-pack
description: Use when producing, explaining or reviewing an Attest evidence pack for an AI system (running attest evaluate, interpreting statuses, adding a checker or a mutation).
---

# Attest compliance pack

## When to use

- Running `attest evaluate` on a scenario or walking a reviewer through a pack.
- Adding an obligation checker, an attestation mapping or a mutation scenario.

## Hard rules

- Never call a pack "compliant". Statuses are evidence levels: `proven_by_scan`,
  `attested_by_document`, `gap`, `missing`, `not_applicable`.
- Never edit a `sha256` in `evidence-manifest.yaml` to make a check pass. Fix the document, re-sign
  and re-attest, or leave the obligation `missing`.
- Never edit vendored rules in `rules/`. Fix at `ai-compliance-pentest`, bump the pinned commit and
  `rules/PROVENANCE.md`.
- Applicability is judged at `scope.yaml` `as_of`, including rules that take effect in 2027-2028.
- `partial` and `conditional` obligations are only `proven_by_scan` when the machine criteria pass
  and the required attestation documents verify.
- A status change needs a base-scenario assertion and a row in `golden/mutations.yaml` in the same
  PR. Keep `content_digest` deterministic.
- Work in a worktree from `origin/main`, one issue, one PR; never merge with red `test` or `sast`.

## Procedure

1. Read `AGENTS.md` and the issue you are working on; claim the issue before starting.
2. Run `uv sync` and `uv run attest evaluate --scenario scenarios/demo-bank-cv-screening --out build/demo`.
3. Read the summary counts first; then every `gap` (failing criterion) and every `missing`
   (absent or unverified evidence). Quote rule ids and evidence paths, never general impressions.
4. To add a checker: add the function at the end of `src/attest/checkers.py`, return
   `CriterionResult` per criterion with the evidence path, declare `requires_docs` when the rule is
   `partial` or `conditional`, and add pass and fail mutations.
5. To change evidence: edit the document, update its hash and signer in the manifest only when the
   signer actually re-attested it, then re-run the pack.
6. Run `make check`, then record anything non-obvious with `uv run python tools/lessons.py add`.
7. Open the PR using the template; fill the QA checklist completely.
