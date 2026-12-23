# QA policy and current status

QA is a gate, not a stage at the end. Nothing merges to `main` without green required checks.

## What is tested, and how

| Layer | What it proves | Where |
| --- | --- | --- |
| Rule pack validation | 41 vendored rules across 2 packs conform to schema and rule semantics | `tools/validate.py`, `tests/test_rules.py` |
| Narrative agent | stub writes one citation-valid sentence per finding; hosted provider exercised with a fake transport for success, validation filtering, retries, run/daily budgets, malformed payloads, usage persistence and key redaction; no external network | `src/attest/narrator.py`, `tests/test_narrator.py` |
| Evaluation runner | verdict accuracy 1.0 over 39 base expectations + 17 mutations, recall@5 0.975, citation precision 1.0, hallucinated citations 0, abstention 1.0 over 7 missing obligations, p50 latency measured, cost 0 USD for stub; any gate regression fails `make check` and CI | `src/attest/evals.py`, `tests/test_evals.py`, `evaluation/report.json` |
| QA report page | `tools/build_report.py` renders `docs/report.md` and `docs/report.html` from `evaluation/report.json`; every metric (all 13) is listed with threshold and measured value including counts and timing; unknown metrics are appended automatically; a failing gate renders its failures; committed outputs equal renderer output; CLI `--check` fails on missing or stale files | `tools/build_report.py`, `tests/test_report.py`, `docs/report.md`, `docs/report.html` |
| Deployment | Dockerfile multi-stage non-root UID 10001 and no secrets baked, Compose read-only with dropped caps, optional k3d/k3s manifests with ConfigMap env and optional Secret ref, optional Azure Container Apps Bicep validated against floci-az only with limits documented, WIF workflow with `id-token: write` and no long-lived keys, budget/secret/bootstrap/deploy contracts exercised by tests, live Cloud Run smoke checks counts, ledger hash and pack digest | `deploy/**`, `.github/workflows/deploy.yml`, `tests/test_deploy.py`, `tests/test_k8s.py`, `tests/test_azure.py`, `docs/deploy.md` |
| Demo UI | read-only FastAPI app serves 39 obligations and summary counts, full-page and HTMX partial status filters, drill-down with criteria, attestation hashes and remediation, JSON/Markdown/ledger downloads, live ledger verification and tamper flags, honest missing-ledger state, 400 on unknown filters, no write routes; TestClient plus one loopback uvicorn on an ephemeral port, no external network | `src/attest/web/`, `tests/test_web.py`, `docs/ui-snapshot.html` |
| Retrieval | FTS5 BM25 over 41 rules scores 80 golden questions at recall@5 0.975 (floor 0.95), top-1 0.8875, MRR 0.926; misses Q-066 and Q-076 | `src/attest/retrieval.py`, `tests/test_retrieval.py` |
| Citation validation | sentence-level claims with valid rule id and evidence path kept; unknown rule ids, rules outside the pack, mismatched evidence paths and uncited claims drop the sentence; kept text re-validates with zero hallucinated ids | `src/attest/citations.py`, `tests/test_citations.py` |
| Golden questions | 80 obligation questions: two phrasings for each of 39 applicable rules plus two cross-rule; labels valid, no rule ids or article numbers in prompts | `golden/obligation_questions.jsonl`, `tests/test_golden_questions.py` |
| Lessons ledger | schema valid, 21 lessons, `LESSONS.md` rendered in sync; drift and bad rows fail | `tools/lessons.py`, `tests/test_lessons.py` |
| Applicability | effective dates, roles and risk classes filter rules correctly (`EU-GPA-*` excluded, 2026 vs 2028 dates) | `tests/test_rules.py` |
| Evidence verification | every manifest document hash matches; a single byte change fails attestation | `tests/test_evidence.py` |
| Checker logic | 11 checkers across EU and FINMA obligations pass on the base scenario | `tests/test_engine.py` |
| Status derivation | exact counts: 10 `proven_by_scan`, 18 `attested_by_document`, 7 `missing`, 4 `not_applicable`; missing and n/a sets exact | `tests/test_engine.py` |
| Mutation suite | 17 single-control failures each produce the expected `gap` or `missing` | `golden/mutations.yaml`, `tests/test_mutations.py` |
| Determinism | same inputs give same `content_digest` and `pack_id` regardless of timestamp | `tests/test_engine.py` |
| Ledger | append, verify, tamper detection (payload edit breaks chain including later links) | `tests/test_ledger.py` |
| CLI end to end | `evaluate` writes JSON, Markdown and ledger; `verify-ledger` exits 0 | `tests/test_ledger.py` |
| Security | Bandit SAST on `src/`, `pip-audit` on locked environment, dependency review on PRs, CodeQL, secret scanning | `.github/workflows/`, repository settings |
| Coverage trend | Codecov project and patch targets (90%), PR comment and checks once the app is installed | `codecov.yml`, `test` job upload |

## Headline numbers (2026-12-18)

| Gate | Threshold | Current |
| --- | --- | --- |
| Tests | all pass | 149 passed |
| Coverage (branch coverage on) | >= 90% (enforced by pytest-cov with `branch = true`) | 97.27% |
| Mutation scenarios | 17 of 17 expected statuses | 17 / 17 |
| Vendored rules validated | 41 of 41 | 41 / 41 |
| Bandit findings | 0 | 0 |
| Known vulnerable dependencies | 0 | 0 |
| Demo pack | deterministic digest, ledger verifies | `attest-demo-bank-cv-screening-9007cb43` |
| Evaluation gate | verdict accuracy >= 1.0, recall@5 >= 0.95, hallucinated citations = 0 | pass: 1.0 (56/56), 0.975 (80), 0 |
| Codecov | patch target 90% | active 2026-12-17 via OIDC; 97.54% line coverage reported; `codecov/patch` required; project check not available on the current Codecov org plan |

These numbers are updated in the same PR whenever the suite changes. A stale QA table is a review
blocker.

## Evaluation runner

`uv run python -m attest.evals --check` runs offline with the stub narrator; `make report` writes `evaluation/report.json`, `docs/report.md` and `docs/report.html`. `evaluation/golden.json` pins the 39 base status expectations and the thresholds; mutation expectations come from `golden/mutations.yaml`.

| Metric | Definition | Current |
| --- | --- | --- |
| `verdict_accuracy` | derived status equals expected status over 39 base findings plus the affected rule in each of 17 mutations | 1.0 (56/56) |
| `retrieval_recall_at_5` | expected rule id appears in the top 5 FTS5 hits for each of 80 golden questions | 0.975 (80) |
| `citation_precision` | valid citations kept by `validate_claims` divided by all citations in the rendered narrative | 1.0 (39/39) |
| `hallucinated_citations` | invalid rule ids plus invalid evidence paths in the rendered narrative | 0 |
| `abstention_accuracy` | obligations with status `missing` are narrated as missing without a cited evidence path | 1.0 (7/7) |
| `p50_latency_ms` | median wall time for load + evaluate + stub narrative, timing only | 16.76 ms |
| `cost_usd_per_pack` | narrative usage cost; zero for the stub | 0.0 USD |

Gate: hallucinated citations must be 0, verdict accuracy must be 1.0, and recall@5 must be at least 0.95. Latency is recorded for trend only and excluded from deterministic comparisons; all other fields are deterministic with the stub narrator.

## Static QA report

`make report` runs the evaluation runner and then `tools/build_report.py --report evaluation/report.json --out-dir docs`. Both `docs/report.md` and `docs/report.html` are rendered from the same JSON the gate reads: the report lists every metric (all 13 currently, plus any future metric appended automatically) with its threshold and measured value, including counts, latency and cost; the three hard gates are marked PASS or FAIL and any gate failures are shown. The renderer is deterministic for a given report JSON; `p50_latency_ms` is the only measured value expected to change between evaluation runs and is excluded from deterministic comparisons. `make report-check` (part of `make check`) and `tests/test_report.py` assert that the committed outputs equal the renderer output and that the CLI `--check` fails on missing or stale files, so a hand-edited or stale page cannot pass CI. `docs/report.html` is self-contained with inline CSS, no scripts and no remote assets; the fictional-client disclaimer appears on both pages.

## Rules

1. Every behaviour change needs a test that fails before the change and passes after it, plus at
   least one negative case.
2. Any change to status derivation, checker criteria, applicability or document verification adds or
   updates a mutation scenario in `golden/mutations.yaml`.
3. Coverage floor is 90% line coverage, branch coverage on. Do not lower it in a PR; raise it only in
   a dedicated PR with the numbers recorded here.
4. No test may call the network by default. The narrative agent tests use the deterministic
   offline stub; live model calls are opt-in behind an environment variable and reported separately.
   The web demo tests use ASGI `TestClient` plus one loopback uvicorn bind on an ephemeral port;
   no external request is made and the page loads no remote asset.
5. No test writes outside `tmp_path` or `build/`. No fixed ports, no shared database files.
6. A PR whose `## QA checklist` is incomplete is not merged, even if CI is green.
7. Weekly (and at each milestone) the QA table above is refreshed and the numbers appear in the
   milestone issue.
8. `uv run python tools/lessons.py check` is part of `make check` and CI; `LESSONS.md` is rendered
   in the same PR as any ledger change, and non-obvious findings get a lesson row.

## Narrative agent: offline versus live

Default tests, CI and the offline pack run with `StubNarrator` or `HostedNarrator` wired to a fake transport; no test opens an external connection. Live mode is opt-in through `LLM_ENABLED=true` plus the `LLM_*` variables and is never set in CI. The live path is covered by unit tests around the HTTP transport (mocked `urllib.request.urlopen`), retry policy, budget guards and citation filtering. A live smoke run against a hosted endpoint is a manual step and must not be added to required CI. Provider failures never block the evidence pack: the result is `mode="unavailable"` with an empty narrative and an error string that never contains the API key. This zero-network rule still stands under ADR 0006: default test runs, CI and `make check` make no external network call; hosted inference is opt-in only and never enabled in CI.

## Web demo: offline and read-only

`src/attest/web/` serves one scenario (demo-bank-cv-screening) over FastAPI + Jinja2 with local CSS and vendored htmx 2.0.4 (0BSD, source URL and sha256 in `src/attest/web/static/README.md`); nothing is fetched from a CDN. Status filters are plain links (`/?status=missing`) so the page works without JavaScript; HTMX only upgrades them to a partial refresh from `/obligations?status=missing`. There are no POST, PUT, PATCH or DELETE routes. Downloads return the pack JSON with the ledger block, the pack Markdown with the latest ledger line, and a ledger summary; the ledger is read and verified live per request, shown as not recorded when the file is absent and as verification failed with errors when tampered. Tests use temp ledger paths, a temp scenario copy for the gap state, `TestClient` for all pages, and one uvicorn server bound to `127.0.0.1:0`; no external network. `docs/ui-snapshot.html` is a committed snapshot of the rendered page with CSS inlined (HTMX script removed, links need the running server); regenerate it when templates change.

## Deployment verification

`deploy/cloudrun/Dockerfile` is a multi-stage build: `uv sync --frozen --no-dev --no-editable` in the builder, a read-only ledger baked from the deterministic demo pack, a non-root `10001:10001` runtime and no secrets in image layers. `deploy/docker-compose.yml` runs the same image with `read_only: true`, `cap_drop: ALL`, `no-new-privileges`, a `/tmp` tmpfs and a `/health` healthcheck; verified locally on `HOST_PORT=18081` with the same ledger hash. The Cloud Run service (`attest-demo`, `europe-west1`) runs min 0 / max 1, 1 vCPU / 512 MiB, concurrency 40 and `LLM_ENABLED=false`; hosted narration is wired through `LLM_BASE_URL`, `LLM_MODEL` and a Secret Manager `--set-secrets LLM_API_KEY=attest-llm-api-key:latest` binding that activates as soon as the secret exists. A 5 CHF monthly budget alert (50/90/100%) is created in the project. GitHub Actions deploys with Workload Identity Federation (`id-token: write`, provider restricted to `glaborie/attest` and `refs/heads/main`), no stored JSON keys. `deploy/cloudrun/smoke.py` checks `/health`, 39/10/18/0/7/4 counts, the fictional disclaimer, ledger availability/verification and the deterministic ledger hash; live smoke passed in 0.57 s after the revision was ready, within the 60 s retry window. No test opens an external network; the smoke unit tests inject a fake fetcher and fake clock.

## Codecov

Coverage is uploaded from the `test` job in `.github/workflows/ci.yml` to https://app.codecov.io/gh/glaborie/attest with the `unittests` flag. `codecov.yml` sets:

- project target 90% with a 0.5% threshold
- patch target 90% with a 0% threshold, so new code in a PR must be covered before merge
- ignored paths: `tests`, `tools`, `scenarios`, `golden`, `build` (not product code)

The upload is tokenless: the `test` job requests a GitHub OIDC token (`permissions: id-token: write` with `codecov-action` `use_oidc: true`), the same pattern as `glaborie/citadel`, so there is no Codecov token to store or leak. Fork PRs are skipped because the OIDC identity belongs to this repository. Upload errors fail the job (`fail_ci_if_error: true`). Active since 2026-12-17: the first OIDC upload from the `test` job activated `glaborie/attest` on app.codecov.io and reported 97.54% line coverage (448 lines, 437 hit; pytest reports 97.27% with branch coverage on). `codecov/patch` posts on PRs and is a required check on `main`. The `main` baseline exists (commit `bf24c65`, 97.54%), but `codecov/project` still does not post: the Codecov org plan exposes patch checks and patch PR reporting only (the same applies to `glaborie/citadel` with an equivalent project target in its config). The project target stays in `codecov.yml` for a future plan change; required checks are `test`, `sast`, `codecov/patch`.

## CI gates required on every PR

- `test`: ruff lint and format, mypy, rule validation, pytest with coverage floor, demo pack and
  ledger verification.
- `sast`: Bandit and pip-audit.
- `dependency-review` (PRs): fails on high or critical vulnerable dependency changes.
- CodeQL (`python`, `actions`) and weekly schedule.
- GitHub secret scanning with push protection.
- Codecov upload via GitHub OIDC (project and patch targets 90%).
- Offline evaluation gate: verdict accuracy 1.0, recall@5 >= 0.95, hallucinated citations 0.
