## What and why

Closes #

## QA checklist (all required)

- [ ] `make check` passes locally (lint, format, mypy, rule validation, Bandit, pip-audit, pytest with 90% coverage floor, demo pack, ledger verification)
- [ ] Codecov patch coverage >= 90% when Codecov checks are active on the PR (project target 90%, tokenless OIDC upload)
- [ ] Tests added or updated for every behaviour change; failing case covered (not only the happy path)
- [ ] If a derived status changed: base-scenario assertion and new/updated row in `golden/mutations.yaml`
- [ ] No secrets, no real client data; the demo client stays fictional
- [ ] Docs updated in this PR (README / AGENTS / docs/QA / docs/scope / ADR as applicable)
- [ ] Lesson recorded with `uv run python tools/lessons.py add ...` (or the PR states why there is none); `LESSONS.md` rendered
- [ ] Rebased on `origin/main` and `make check` re-run after rebase
- [ ] No human-review path touched, or `needs-human-review` label applied and merge left to Guillaume

## How it was verified

<!-- commands run and their result -->
