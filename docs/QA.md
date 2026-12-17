# QA policy and current status

QA is a gate, not a stage at the end. Nothing merges to `main` without green required checks.

## What is tested, and how

| Layer | What it proves | Where |
| --- | --- | --- |
| Rule pack validation | 41 vendored rules across 2 packs conform to schema and rule semantics | `tools/validate.py`, `tests/test_rules.py` |
| Lessons ledger | schema valid, 7 lessons, `LESSONS.md` rendered in sync; drift and bad rows fail | `tools/lessons.py`, `tests/test_lessons.py` |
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

## Headline numbers (2026-12-17, M0 scaffold)

| Gate | Threshold | Current |
| --- | --- | --- |
| Tests | all pass | 37 passed |
| Coverage (branch coverage on) | >= 90% (enforced by pytest-cov with `branch = true`) | 96.27% |
| Mutation scenarios | 17 of 17 expected statuses | 17 / 17 |
| Vendored rules validated | 41 of 41 | 41 / 41 |
| Bandit findings | 0 | 0 |
| Known vulnerable dependencies | 0 | 0 |
| Demo pack | deterministic digest, ledger verifies | `attest-demo-bank-cv-screening-9007cb43` |
| Codecov | config valid; project and patch targets 90% | configured; upload activates when `CODECOV_TOKEN` is set (issue #18) |

These numbers are updated in the same PR whenever the suite changes. A stale QA table is a review
blocker.

## Rules

1. Every behaviour change needs a test that fails before the change and passes after it, plus at
   least one negative case.
2. Any change to status derivation, checker criteria, applicability or document verification adds or
   updates a mutation scenario in `golden/mutations.yaml`.
3. Coverage floor is 90% line coverage, branch coverage on. Do not lower it in a PR; raise it only in
   a dedicated PR with the numbers recorded here.
4. No test may call the network by default. The week 2 narrative agent tests use the deterministic
   offline stub; live model calls are opt-in behind an environment variable and reported separately.
5. No test writes outside `tmp_path` or `build/`. No fixed ports, no shared database files.
6. A PR whose `## QA checklist` is incomplete is not merged, even if CI is green.
7. Weekly (and at each milestone) the QA table above is refreshed and the numbers appear in the
   milestone issue.
8. `uv run python tools/lessons.py check` is part of `make check` and CI; `LESSONS.md` is rendered
   in the same PR as any ledger change, and non-obvious findings get a lesson row.

## Codecov

Coverage is uploaded from the `test` job in `.github/workflows/ci.yml` to https://app.codecov.io/gh/glaborie/attest with the `unittests` flag. `codecov.yml` sets:

- project target 90% with a 0.5% threshold
- patch target 90% with a 0% threshold, so new code in a PR must be covered before merge
- ignored paths: `tests`, `tools`, `scenarios`, `golden`, `build` (not product code)

One-off onboarding (human, tracked in issue #18): sign in at app.codecov.io with GitHub, install the Codecov GitHub App on `glaborie/attest`, copy the repository upload token, then run `gh secret set CODECOV_TOKEN -R glaborie/attest`. Until the secret exists, CI logs a warning and skips the upload without failing. With the secret present, upload errors fail the job (`fail_ci_if_error: true`). Once `codecov/project` and `codecov/patch` appear on a PR, add both to the `main` branch protection required checks.

## Codecov

Coverage is uploaded from the `test` job in `.github/workflows/ci.yml` to https://app.codecov.io/gh/glaborie/attest with the `unittests` flag. `codecov.yml` sets:

- project target 90% with a 0.5% threshold
- patch target 90% with a 0% threshold, so new code in a PR must be covered before merge
- ignored paths: `tests`, `tools`, `scenarios`, `golden`, `build` (not product code)

One-off onboarding (human, tracked in issue #18): sign in at app.codecov.io with GitHub, install the Codecov GitHub App on `glaborie/attest`, copy the repository upload token, then run `gh secret set CODECOV_TOKEN -R glaborie/attest`. Until the secret exists, CI logs a warning and skips the upload without failing. With the secret present, upload errors fail the job (`fail_ci_if_error: true`). Once `codecov/project` and `codecov/patch` appear on a PR, add both to the `main` branch protection required checks.

## CI gates required on every PR

- `test`: ruff lint and format, mypy, rule validation, pytest with coverage floor, demo pack and
  ledger verification.
- `sast`: Bandit and pip-audit.
- `dependency-review` (PRs): fails on high or critical vulnerable dependency changes.
- CodeQL (`python`, `actions`) and weekly schedule.
- GitHub secret scanning with push protection.
- Codecov upload (project and patch targets 90%) once `CODECOV_TOKEN` is configured.
