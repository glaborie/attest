# Lessons learned

Generated from `lessons/lessons.jsonl` by `tools/lessons.py render`. Do not edit by hand.

| ID | Date | Area | Lesson | Durable change |
| --- | --- | --- | --- | --- |
| L-0001 | 2026-12-17 | rules | Vendored packs are an explicit allow-list. A test must assert the exact pack set and rule count so an extra file cannot slip in. | tests/test_rules.py asserts 2 packs and 41 rules; rules/PROVENANCE.md names the two vendored packs. (#12) |
| L-0002 | 2026-12-17 | qa | Chain verification must advance on the recomputed hash so one tampered entry invalidates every later link. | ledger.verify walks the expected chain; tests/test_ledger.py asserts both hash mismatch and prev_hash failure. (#12) |
| L-0003 | 2026-12-17 | engine | A scan proves only its machine criteria. Partial and conditional rules need both a passing scan and a verified attestation; otherwise the status is missing. | ADR-0002 and evaluate.py enforce both sides; mutations datasheet_deleted_for_partial_rule and oversight_assignment_deleted_for_conditional_rule pin it. (#12) |
| L-0004 | 2026-12-17 | qa | Never publish QA numbers before the gate has run. Refresh every headline table from measured output in the same PR. | Numbers aligned after make check; docs/QA.md makes a stale QA table a review blocker. (#12) |
| L-0005 | 2026-12-17 | rules | Applicability is judged at the scenario as_of date. The demo uses 2028-01-15 and tests both sides of the date boundary. | scope.yaml sets as_of 2028-01-15; test_effective_dates_and_roles_are_respected checks EU-LOG-001 absent in 2026 and present in 2028. (#12) |
| L-0006 | 2026-12-17 | ci | Gate third-party integrations on secret presence with an explicit warning and track onboarding as its own issue; never leave a silently disabled step. | ci.yml warns when CODECOV_TOKEN is empty and uploads with fail_ci_if_error once it exists; onboarding is issue #18. (#17 #19) |
| L-0007 | 2026-12-17 | ci | Never put an unquoted hash in a YAML plain scalar. Quote the run command or keep hashes out of messages. | Codecov warning message drops the hash; this lesson row; make check covers the lessons ledger. (#19 #21) |
| L-0008 | 2026-12-17 | ci | Prefer tokenless OIDC uploads for public repos with the Codecov app connected: nothing to store, rotate or leak. Keep a token path only where OIDC is unavailable. | test job grants id-token: write and codecov-action v7 uses use_oidc: true, skipping fork PRs; supersedes the token-gating part of L-0006. (#18 #24) |
| L-0009 | 2026-12-17 | ci | The project status appears only after the default branch has a coverage report. Merge onboarding, let the push build upload the baseline, then add codecov/project to required checks; requiring it before the baseline locks every PR. | codecov/patch added to required checks now; codecov/project tracked in issue #18 and added after the main push upload; docs/QA.md records the sequence. (#18 #25) |
| L-0010 | 2026-12-17 | qa | Synthetic generators may draft phrasings; ground-truth labels for obligation retrieval must come from the vendored rule packs and be validated deterministically. | golden/obligation_questions.jsonl curated by hand from the rule packs; tests/test_golden_questions.py validates labels against applicable rules. (#2) |
| L-0011 | 2026-12-17 | qa | Golden questions must describe the problem in business or compliance language and never contain rule ids, article numbers or annex numbers. | tests/test_golden_questions.py rejects rule ids, art. and annex in every question; all 80 curated questions comply. (#2) |
| L-0012 | 2026-12-17 | ci | Check the Codecov org plan before requiring project checks: Team-plan orgs get patch checks and patch PR reporting only, regardless of codecov.yml or a base report. Supersedes the assumption in L-0009. | Onboarding closed with test, sast and codecov/patch required; project target kept in codecov.yml for a future plan upgrade; docs/QA.md, WORKFLOW.md, AGENTS.md and README corrected. (#18 #25 #26) |
| L-0013 | 2026-12-17 | engine | Validate at sentence granularity and drop the whole sentence when any citation fails; require at least one citation per kept sentence, and re-validate rendered output to prove it is clean. | src/attest/citations.py validate_claims; tests/test_citations.py covers mixed sentences, uncited claims, wrong-rule evidence paths, out-of-pack rules and idempotent revalidation. (#4) |
| L-0014 | 2026-12-17 | engine | Report retrieval misses openly and set thresholds from measured results. Do not add embeddings or a vector store until the lexical baseline falls below the target. | tools/eval_retrieval.py reports recall@5, top-1, MRR and misses; tests/test_retrieval.py asserts recall@5 >= 0.95; Qdrant adapter deferred. (#3) |
| L-0015 | 2026-12-17 | engine | Make hosted inference optional and fail closed: check budgets before the call, filter every returned sentence through the citation validator, and return mode unavailable with an empty narrative on error while the deterministic pack still ships. Keys stay in env and never in results or errors. | src/attest/narrator.py HostedNarrator with budget guards, retries, usage ledger and redaction; .env.example; tests/test_narrator.py with fake transport only. (#5) |
| L-0016 | 2026-12-17 | qa | Gate the filtered output on hallucinated citations 0 and report raw dropped claims separately; measure abstention on obligations with missing evidence so filtering cannot silently hide a bad statement. | src/attest/evals.py evaluate_citations and evaluate_abstention; evaluation/golden.json thresholds; tests/test_evals.py fixtures with hallucinations, wrong paths and uncited claims. (#6) |

## How to add a lesson

```bash
uv run python tools/lessons.py add --area qa --trigger "what happened" --lesson "what to remember" --change "the durable fix" --links "#12"
```

A lesson without a durable change (test, checker, tool, doc rule) is rejected. See `docs/adr/0004-self-improvement-loop.md`.
