# attest

[![codecov](https://codecov.io/gh/glaborie/attest/graph/badge.svg?branch=main)](https://app.codecov.io/gh/glaborie/attest)

**Evidence-carrying compliance packs for AI systems.** For each obligation that applies to a system, a pack says exactly one of: `proven_by_scan`, `attested_by_document`, `gap`, `missing`, `not_applicable`, with the rule text, the machine checks, the signed document behind each attestation, and a hash-chained ledger entry.

> Status: week 3 of 3 (target v0.1 on 2027-01-08). The evidence engine, golden questions, citation validator, retrieval, offline/hosted narrator, offline evaluation gate, read-only web demo and public Cloud Run demo are in place. The static report page and release arrive in week 3. Progress is tracked in GitHub Issues. Not legal advice.

**Live read-only demo:** https://attest-demo-zrwg3yd4wa-ew.a.run.app (GCP Cloud Run, `europe-west1`; deterministic stub narrator, no model spend; scale-to-zero, max 1 instance, 5 CHF monthly budget alert).

## QA at a glance

| Gate | Current (2026-12-17, M0) |
| --- | --- |
| Tests | 128 passed, coverage 97% with branches (floor 90%, enforced by pytest-cov) |
| Mutation scenarios | 17 / 17 single-control failures produce the expected status |
| Rule packs validated | 41 / 41 rules across EU AI Act and FINMA |
| SAST and dependencies | Bandit 0 findings, pip-audit 0 known vulnerabilities, CodeQL on python and actions |
| Codecov | active since 2026-12-17: tokenless OIDC upload, 97.54% line coverage reported; `codecov/patch` target 90% and required; the Codecov org plan posts patch checks only (project check unavailable, same as citadel) |
| Citation validator | claims without a valid rule id or rule-owned evidence path are dropped whole; re-validating kept text yields zero hallucinated ids |
| Golden questions | 80 curated pairs: 2 phrasings for each of 39 applicable rules plus 2 cross-rule; no rule ids or article numbers in questions |
| Narrative agent | offline stub deterministic and citation-valid; hosted API opt-in with token/cost budgets, retries and fail-closed unavailable result; no external network in default tests |
| Retrieval | SQLite FTS5 BM25 over 41 rules on 80 golden questions: recall@5 0.975, top-1 0.8875, MRR 0.926; misses Q-066 and Q-076 |
| Deployment | multi-stage non-root Docker image, Cloud Run min 0/max 1, 1 vCPU/512 MiB, WIF-only GitHub deploy, Secret Manager hook, 5 CHF monthly budget alert, local Compose parity; smoke checks counts and ledger hash |
| Demo UI | read-only FastAPI + Jinja2 page for one scenario, vendored HTMX (no CDN), 39 obligations with status chips and drill-down, query/partial filters, downloads and ledger verification |
| Evaluation gate | verdict accuracy 1.0 (56/56: 39 base + 17 mutations), recall@5 0.975 (80 questions), citation precision 1.0, hallucinated citations 0, abstention 1.0 (7 missing), p50 16.22 ms, cost 0 USD (stub); gated in make check and CI |
| Lessons ledger | 19 lessons validated and `LESSONS.md` rendered in sync by CI |
| Demo pack | deterministic digest `9007cb43...`, ledger entry verified |

Every PR from this repository runs the same gates plus dependency review and a tokenless Codecov upload via GitHub OIDC; `main` is protected and requires `test` and `sast`. The full policy, what each test layer proves, and the rules for adding tests are in [docs/QA.md](docs/QA.md). A stale QA table blocks review.

## Self-improvement

Attest keeps what it learns. `lessons/lessons.jsonl` is an append-only ledger of non-obvious findings, each with a durable change (test, checker, tool, doc rule); `LESSONS.md` is its human view and CI fails if the two drift. Repeated manual steps become tested tools under `tools/`; a procedure that works twice becomes an agent skill under `skills/`. The loop is recorded in [ADR 0004](docs/adr/0004-self-improvement-loop.md).

## Narrative agent (hosted, opt-in)

The deterministic evidence pack needs no model. Narrative generation has two modes:

- **Stub (default in tests and CI):** `StubNarrator` writes one deterministic sentence per obligation with a valid `[RULE-ID]` or `[RULE-ID](evidence/path)` citation. No network, no cost.
- **Hosted (opt-in):** any OpenAI-compatible `/chat/completions` endpoint with `LLM_ENABLED=true`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`. See `.env.example`; `.env` is gitignored and Cloud Run should read the key from Secret Manager. Responses pass through `validate_claims`, so invalid rule ids, mismatched evidence paths and uncited claims are dropped before rendering. Per-run and per-day token budgets are checked before the call; input/output tokens, request count, model id and estimated USD cost are recorded in `LLM_USAGE_FILE`. Timeouts and provider errors return `mode="unavailable"` with an empty narrative so the deterministic pack is still delivered.

## Why it exists

Most AI compliance output is prose someone has to trust. Attest turns it into an artefact a reviewer can check:

- **Obligations are data.** Rule packs carry an id, provision, effective date, role and risk-class scope, and whether a scanner can verify any of it (`full`, `partial`, `conditional`, `none`).
- **Evidence has a level, not an opinion.** A scanner either proved the machine-checkable criteria or it did not. A document either hashes to what was signed, or it is not attested. Everything else is missing.
- **Every run is chained.** Each pack's content digest is appended to a hash-chained JSONL ledger, so a later edit to the pack breaks verification.

The demo scenario is deliberately fictional: **Alpenrose Bank AG (fictional)** deploying **CV-Screen**, a high-risk (Annex III 4(a)) CV-screening agent, assessed on 2028-01-15. At that date 39 obligations apply across the EU AI Act as amended by the Digital Omnibus and the Swiss FINMA regime: 10 proven by scan, 18 attested by document, 7 missing, 4 not applicable.

## What this is not

- Not a conformity assessment and not legal advice.
- Not a scanner of arbitrary customer clouds: the evidence bundle is structured input.
- Not multi-tenant, and no LLM is required to produce the deterministic pack.

## Quickstart

```bash
uv sync
uv run attest evaluate --scenario scenarios/demo-bank-cv-screening --out build/demo
uv run attest verify-ledger build/ledger.jsonl
uv run attest serve            # read-only demo at http://127.0.0.1:8000 (PORT honoured)
docker compose -f deploy/docker-compose.yml up --build  # same image as Cloud Run, http://127.0.0.1:8000
```

Outputs `build/demo.pack.json`, `build/demo.pack.md` and `build/ledger.jsonl`. The run is deterministic: same inputs, same `content_digest`. The web demo serves that scenario and verifies `build/ledger.jsonl`; a static HTML snapshot of the page is in `docs/ui-snapshot.html`.

```bash
uv run pytest -q              # engine, manifest hashes, 17 mutation scenarios, ledger
uv run python tools/validate.py
```

## Repository map

| Path | What it is |
| --- | --- |
| `rules/` | Vendored obligation packs (EU AI Act, FINMA) with provenance; do not edit here |
| `scenarios/demo-bank-cv-screening/` | Fictional client: system card, scope, 10 scanner outputs, 21 signed documents |
| `src/attest/` | Rules loader, evidence bundle, deterministic checkers, status engine, ledger, renderer, citations, retrieval, narrator, evals, CLI |
| `src/attest/web/` | Read-only FastAPI + Jinja2 demo with vendored HTMX 2.0.4, local CSS and templates (no CDN) |
| `docs/ui-snapshot.html` | Self-contained HTML snapshot of the demo page (CSS inlined) |
| `deploy/` | Cloud Run Dockerfile, `bootstrap.sh`, `deploy.sh`, smoke check and local Docker Compose |
| `docs/deploy.md` | Live URL, hosting constraints, budget, WIF workflow, local Compose, rollback and smoke checks |
| `evaluation/` | Golden status expectations, thresholds and the committed offline evaluation report |
| `golden/mutations.yaml` | 17 single-control failures with the status the engine must return |
| `docs/scope.md` | 3-week delivery plan, dates, cut order, definition of done |
| `docs/adr/` | Decision records: rule reuse, status semantics, deployment target |
| `docs/WORKFLOW.md` | Issue tracking, worktrees, PR rules, CI pipeline, documentation duties |
| `lessons/`, `LESSONS.md` | Append-only lessons ledger and its generated human view, checked in CI |
| `skills/` | Agent skills derived from repeated procedures (`attest-compliance-pack`) |
| `tools/` | Tested utilities: rule-pack validator, lessons CLI and retrieval evaluator |
| `codecov.yml` | Codecov project and patch coverage gates (90%) |

## CI and security gates

Every PR runs lint and format (`ruff`), type check (`mypy`), rule validation, the lessons ledger check, the offline evaluation gate (`verdict_accuracy` 1.0, `retrieval_recall_at_5` >= 0.95, `hallucinated_citations` 0), `pytest`, demo pack and ledger verification, Bandit SAST, `pip-audit`, dependency review, CodeQL (`python`, `actions`), and uploads coverage to Codecov tokenless via GitHub OIDC (`codecov.yml`: project target 90%, patch target 90%; onboarding status in `docs/QA.md`). Dependabot checks `uv` and Actions weekly; GitHub secret scanning and push protection are enabled. `main` is protected: PRs and required checks only, no force pushes.

The working agreement for humans and coding agents (worktree per change, branch, PR, issue tracking, documentation duties, human-review triggers) is in [AGENTS.md](AGENTS.md) and [docs/WORKFLOW.md](docs/WORKFLOW.md). Parallel agents (Orca, T3 Code or any orchestrator) coordinate through GitHub issues: one issue, one worktree, one PR, at most three in flight.

## Provenance

Rule packs are vendored unchanged from [`glaborie/ai-compliance-pentest`](https://github.com/glaborie/ai-compliance-pentest) (MIT), pinned in `rules/PROVENANCE.md`. The evidence-status split and the hash-chained ledger follow Bastion-Agent and Forge. The demo UI vendors htmx 2.0.4 (0BSD) with its source URL and sha256 recorded in `src/attest/web/static/README.md`; no external asset is loaded. The deployed image vendors its Python and OS dependencies through the frozen `uv.lock`; the container runs non-root UID 10001 and loads no model.
