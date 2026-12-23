# Attest: 3-week plan

Status: active. Window: Thu 2026-12-18 to Fri 2027-01-08 (public holidays off: 24, 25 Dec, 1 Jan),
with two buffer days to Tue 2027-01-12. Estimated effort: about 4 h per working day (about 60 h).
Cash budget: 0 CHF for weeks 1 and 2; week 3 demo runs on the free tier with a 5 CHF monthly budget alert and a hard one-instance cap.

## Why this project

The Dec 2026 applications split three ways: regulated-enterprise AI architecture (ZKB, Swiss Life,
Vontobel, Allianz, AXA, Siemens), consultancy and client-facing builder roles (Unit8, Artefact,
Anthropic Applied AI Architect, FDE roles) and applied AI labs (On AI Labs). The portfolio already
speaks for the first and third. It does not speak for the consultancy archetype: nothing public is
client-shaped, live, measured, or costed, and none of the flagships has a public demo or results page.

Attest is that missing artefact: an evidence engine that produces a signed compliance pack in which
each obligation is `proven_by_scan`, `attested_by_document`, `gap`, `missing` or `not_applicable`,
with a live demo, a published measurement of its own accuracy, and a cost per pack.

## Reuse map (80% reuse, 20% new)

| Piece | Taken from | New here |
| --- | --- | --- |
| Obligation packs (EU AI Act, FINMA) and validator | `ai-compliance-pentest` @ 816b1e4, vendored unchanged | selection of ~39 applicable rules, exclusions with reasons |
| What a scan can prove vs what a document must attest | `ai-compliance-pentest` | status engine, document hash verification, signed evidence pack |
| Hash-chained audit ledger | `Bastion-Agent` | JSONL ledger plus CLI verifier |
| Golden set, CI gate, cost and latency reporting | `Forge` | obligation questions, 17 mutation scenarios, citation validation metrics |
| FastAPI + HTMX console shape, swap-in model provider | `Bastion-Agent`, `rigging` | one-screen evidence pack page |
| Public demo deployment | Cloud Run pattern used on other GCP projects | read-only demo, hard budget cap |

## Dated plan

### Week 1: evidence engine (Thu 18 to Wed 23 Dec)

- **D1 Thu 18**: scope, ADRs, vendored rules, fictional client scenario with 21 signed documents and 10 scanner outputs. (Done in M0 scaffold.)
- **D2 Fri 19**: applicability filter and evidence bundle loader with sha256 verification; 11 checkers across EU and FINMA obligations. (Done in M0 scaffold.)
- **D3 Mon 21**: status engine, remediation text, JSON and Markdown pack output, deterministic content digest. (Done in M0 scaffold.)
- **D4 Tue 22**: hash-chained ledger, CLI `evaluate` and `verify-ledger`, CI pipeline.
- **D5 Wed 23**: `golden/obligation_questions.jsonl` with 80 obligation questions (2 phrasings for each applicable rule) and expected rule ids; tests read it; PR merged.
- **Deliverable**: `uv run attest evaluate ...` produces the pack for 39 applicable obligations: 10 proven by scan, 18 attested, 7 missing, 4 not applicable; 17 mutation scenarios pass.

### Week 2: agent, citations, demo UI (Mon 28 Dec to Fri 1 Jan; 1 Jan off)

- **D6-7 Mon 28, Tue 29**: retrieval over the two rule packs (SQLite FTS5 first; Qdrant adapter only if a retrieval metric calls for it).
- **D8 Wed 30**: narrative agent over any OpenAI-compatible endpoint, plus a deterministic offline stub for CI; a validator rejects or drops any claim whose cited rule id or evidence path is not in the pack.
- **D9 Thu 31**: eval runner: verdict accuracy (checker layer, must be 100% on the golden set), citation precision, hallucinated citations (target 0), abstention when evidence is missing, latency and cost per pack; recorded to `evaluation/report.json`.
- **D10 Fri 1 Jan (off)**: no work.
- **Deliverable (by Mon 4 Jan morning)**: FastAPI + HTMX demo page: one scenario, status chips, drill-down with citations, download JSON/MD, ledger hash; `make report` prints every number.

### Week 3: public demo, report, narrative (Mon 4 to Fri 8 Jan)

- **D11 Mon 4**: public read-only demo on GCP Cloud Run, budget cap, no secrets in image; smoke test from a clean browser.
- **D12 Tue 5**: static report page regenerated from `evaluation/report.json`: numbers, method, known failures, cost per pack.
- **D13 Wed 6**: README rewritten as a case study (problem, constraints, architecture, measured result, cost, non-goals); release v0.1.0; 5 issues for v0.2.
- **D14 Thu 7**: 800-1200 word write-up; LinkedIn post; pin the repo.
- **D15 Fri 8**: verification pass: fresh clone, `make demo` reproduces the same `content_digest`, CI green, no em dashes in public text.
- **Optional Azure parity** (only if time remains): Container Apps Bicep validated against the local floci-az emulator, labelled emulator-validated only. Details in ADR-0005.

## Working agreement

Tracked as GitHub issues labelled `week-1`, `week-2`, `week-3` and `optional`. Every change is made in
its own worktree and branch, submitted as a PR and merged only with green `test` and `sast` checks.
Human review is required for changes to rule packs, golden sets, CI, ledger or status rules, or any
deployment, billing or secret change (see `AGENTS.md`, `docs/WORKFLOW.md`). README, AGENTS and docs are
updated in the same PR as the code. QA gates (tests, coverage floor, mutation scenarios, SAST, dependency
review, ledger verification) are enumerated in `docs/QA.md` and visible in the README.

### Self-improvement

Each working session ends by recording any non-obvious lesson in `lessons/lessons.jsonl` (rendered to
`LESSONS.md`) and promoting repeated procedures into `tools/` scripts or `skills/` entries. The
weekly milestone issue notes the review.

## Definition of done

A stranger opens the demo URL, sees 39 obligations with statuses, machine checks, document hashes and
citations, downloads the pack, and verifies it against the ledger entry in under two minutes.
`git clone && make demo` reproduces the same `content_digest`. `make report` regenerates every published
number. CI is green. No claim of production deployment on Azure unless a real subscription was used.

## Cut order if a week slips

1. Azure parity (lowest value: the emulator proves API shape, not enforcement).
2. LLM narrative beyond the deterministic pack (keep pack, validator, report).
3. Scenarios beyond base plus five mutations.

Never cut: live URL, measured numbers, citation validation, ledger verification, case-study README.

## Decisions recorded

- **Demo host: GCP Cloud Run first, local Docker Compose fallback, Kubernetes optional.** The public demo is
  Cloud Run `attest-demo` in `europe-west1` (scale-to-zero, max one instance, 5 CHF monthly budget alert,
  Workload Identity Federation deploy); Docker Compose runs the same image locally for offline review;
  Kubernetes manifests remain optional (#23) and Azure Container Apps Bicep remains optional
  emulator-validated parity (#11). Recorded in [ADR 0005](adr/0005-gcp-cloud-run-and-local-docker.md),
  which supersedes ADR 0003. No open host decision.
- **Narrative model: hosted OpenAI-compatible API only, opt-in.** The deterministic stub narrator is the
  default for tests, CI and the public demo; hosted inference is enabled by `LLM_ENABLED=true` with
  token/cost budgets, fail-closed handling and Secret Manager key storage. Local llama.cpp/vLLM is out of
  scope. Recorded in [ADR 0006](adr/0006-hosted-inference-api.md). No open model decision.
- **Time off:** 24, 25 Dec and 1 Jan off; two buffer days extend the window to Tue 2027-01-12. If more
  days are taken off, the finish line moves day for day.
