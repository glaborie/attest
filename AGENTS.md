# attest

Evidence-carrying compliance packs for AI systems. Python 3.12+, uv, pytest, ruff, mypy.
Hosted on GitHub. Progress is tracked in GitHub Issues; changes land via pull requests.

## Working agreement (binding on every coding agent and human)

1. **Worktree and branch before any change.** Never edit the primary checkout, never commit on `main`.
   Find or open the GitHub issue first, then:
   ```bash
   git fetch origin && git worktree add ../attest-<topic> -b feat/<topic> origin/main
   ```
   Work only inside that worktree, reference the issue in commit messages and in the PR body
   (`Closes #N`).
2. **Pull requests only.** Push the branch, open a PR, and let CI run. `main` is protected: PRs and
   required checks (`test`, `sast`, and `codecov/patch`; plus `codecov/project` only where the Codecov plan posts it) are
   mandatory; no force-push, no bypass.
3. **Auto-merge is allowed when CI is green**, unless the change touches a human-review path:
   - `rules/**` (obligation packs, provenance) and `golden/**`
   - `.github/**`, `CODEOWNERS`, branch protection or repository settings
   - `scenarios/**/evidence-manifest.yaml`, `src/attest/ledger.py`, `src/attest/evaluate.py` status rules
   - deployment, billing, IAM, secrets, or a new runtime dependency or outbound network call
   In that case apply the `needs-human-review` label, leave the PR open and ask Guillaume.
4. **Documentation is part of the change.** Keep `README.md`, this file, `docs/scope.md`, and
   `docs/adr/` up to date in the same PR. If behaviour, a command, a status meaning or the layout
   changes, update the docs before requesting merge. New decisions get an ADR.
5. **No secrets in the repo.** Configuration via environment variables, `.env` gitignored. The demo
   scenario is fictional and must stay labelled as fictional. No em dashes in public text.
6. **Tests first for derived statuses.** Every status rule change needs a base-scenario assertion and
   a mutation in `golden/mutations.yaml`. Keep `content_digest` deterministic.

## QA is non-negotiable

- Every behaviour change comes with tests, including a failing or negative case. Tests first for
  derived statuses.
- Any change to status derivation, checker criteria, applicability or document verification adds or
  updates a mutation row in `golden/mutations.yaml`.
- Coverage floor is 90% and is enforced in pytest; never lower it. Keep Codecov patch coverage at or above 90% on new code and keep `codecov.yml` thresholds aligned with the QA policy.
- No network in default tests; no fixed ports; write only to `tmp_path` or `build/`.
- Fill the PR template QA checklist completely; an incomplete checklist blocks merge even with green
  CI. Refresh `docs/QA.md` and the README QA table in the same PR when numbers change.
- Details: `docs/QA.md`. Required CI context names: `test`, `sast`.

## Parallel work (several agents at once, including Orca and T3 Code)

- **The GitHub issue is the lock.** Before starting, claim the issue: assign yourself, add label
  `in-progress`, and comment with your agent name, worktree path and branch. If it already has a
  claim, pick another issue.
- **One issue, one agent, one worktree, one branch, one PR.** In Orca use a new workspace and in
  T3 Code choose **New worktree** for every thread; never run two agents in the same checkout.
  Name the worktree `attest-<issue>-<slug>` and the branch `<type>/<issue>-<slug>`.
- **Maximum three agents in flight.** Keep PRs small and single-purpose (target under 400 changed
  lines) so rebases stay cheap.
- **Disjoint file ownership.** Each issue lists the paths it touches. No two open issues own the
  same path. Shared files (`README.md`, `AGENTS.md`, `docs/scope.md`, `docs/WORKFLOW.md`,
  `pyproject.toml`, `uv.lock`) are changed only by a PR labelled `area:shared`, one at a time; other
  PRs rebase instead of editing them.
- **Single writer per core module.** `src/attest/evaluate.py`, `src/attest/ledger.py` and
  `src/attest/models.py` are one-PR-at-a-time paths (human-review list). Checkers can be added in
  parallel in separate issues only if they touch disjoint rule IDs; add new checker functions at
  the end of `checkers.py` and rebase.
- **Dependencies between issues** are explicit: `Depends on #N` in the body and label `blocked`
  until the dependency merges. Do not start blocked issues.
- **Rebase before opening and before merging:** `git fetch origin && git rebase origin/main`, then
  rerun `make check` and re-verify the ledger. Never merge another agent's PR; the integrator or
  Guillaume merges.
- Worktrees share the machine's ports and Docker network. Do not assume isolation beyond files and
  Git: use ephemeral ports (`PORT=0` in tests), never a fixed database path, and prefix any container
  or compose project with `attest-<issue>-`.
- Orchestrator threads are ephemeral; status, decisions and results belong in the GitHub issue and
  PR, not only in the orchestrator UI.

## Self-improvement (lessons, tools, skills)

- Every PR that uncovers a non-obvious constraint records it with
  `uv run python tools/lessons.py add --area <area> --trigger ... --lesson ... --change ...`. A
  lesson needs a durable change (test, checker, tool, doc rule); otherwise open an issue instead.
  Run `uv run python tools/lessons.py check` (also part of `make check` and CI) and keep `LESSONS.md`
  rendered in the same PR.
- A manual step performed twice becomes a tested script under `tools/`. A procedure that worked
  twice becomes `skills/<name>/SKILL.md` with frontmatter (`name`, `description`), hard rules and a
  numbered procedure, usable from any agent harness. Update the skill in the same PR that changes
  the procedure.
- Friday and at each milestone, review `LESSONS.md`, promote recurring lessons to tools or skills,
  and note the review in the milestone issue.

## CI and security gates

Required on every PR: lint and format (`ruff`), type check (`mypy src`), vendored rule validation,
`pytest` with a 90% coverage floor, demo pack + ledger verification, Bandit SAST (`bandit -r src`),
Python dependency audit (`pip-audit`), dependency review on PRs, CodeQL (`python`, `actions`), the
offline evaluation gate (`python -m attest.evals --check`: verdict accuracy 1.0, recall@5 >= 0.95,
hallucinated citations 0), and
the Codecov upload (`codecov.yml`: project target 90%, patch target 90%; tokenless via GitHub
OIDC with `id-token: write`, never a stored token). GitHub secret scanning and push protection are enabled on the repository. See
`docs/WORKFLOW.md` and `docs/QA.md`.

## Commands

```bash
uv sync
uv run pytest -q
make demo        # build/demo.pack.json, build/demo.pack.md, build/ledger.jsonl
make check       # lint, typecheck, rule validation, lessons check, eval gate, report check, security, tests, demo pack
make lessons     # validate lessons.jsonl and LESSONS.md sync
make report      # write evaluation/report.json, docs/report.md and docs/report.html
make report-check  # fail if the static report page drifts from evaluation/report.json
make eval-gate   # fail if verdict accuracy, recall@5 or hallucinated citations break the gate
uv run attest serve  # read-only demo at http://127.0.0.1:8000 (PORT honoured)
docker compose -f deploy/docker-compose.yml up --build  # same image as Cloud Run
uv run attest verify-ledger build/ledger.jsonl
```

## Rules of the codebase

- Obligations live in `rules/*/*.json`. They are vendored from `ai-compliance-pentest` and never
  edited here; fix at source and bump `rules/PROVENANCE.md`.
- Statuses are derived, never hand-written: checkers return criteria; the engine derives
  `proven_by_scan`, `attested_by_document`, `gap`, `missing` or `not_applicable`.
- A document counts only when its sha256 matches `evidence-manifest.yaml` and the signer is named.
- Hosted inference is opt-in only; keys come from env and never appear in results or errors; budget checks precede the call and provider failure returns `mode="unavailable"` so the deterministic pack still ships.
- Never lower the evaluation thresholds in `evaluation/golden.json` (`verdict_accuracy` 1.0, `retrieval_recall_at_5` 0.95, `hallucinated_citations` 0); fix the cause or record an ADR. The gate runs in `make check` and CI; `p50_latency_ms` is timing only.
- Narrative claims cite `[RULE-ID]` or `[RULE-ID](evidence/path)`; `validate_claims` drops any
  sentence whose citations do not resolve to a pack finding and its own evidence, and kept text
  must re-validate clean (zero hallucinated ids, zero dropped claims).
- Deployment is human-reviewed: keep Cloud Run `--max-instances=1`, `--min-instances=0`, `LLM_ENABLED=false` unless a hosted key is deliberately provided, no secrets in image/env (Secret Manager only), WIF restricted to `glaborie/attest` + `refs/heads/main`, and no change to budget/IAM/public invoker without approval. Cloud Run reserves `PORT` and `/healthz`; use `/health` and let Cloud Run inject `PORT`.
- The demo UI stays read-only and self-contained: GET routes only, no external CDN or remote assets, plain query links must work without JavaScript (HTMX is vendored and only an enhancement), and ledger status must be honest when the file is missing or tampered.
- The static QA report is generated, never hand-edited: `tools/build_report.py` renders `docs/report.md` and `docs/report.html` from `evaluation/report.json`; every metric must be listed with threshold and measured value; `make report-check` and the tests enforce sync.
- `content_digest` must stay deterministic: no timestamps or random ids inside the digested payload.
- The demo client (Alpenrose Bank AG, fictional) is fictional. Keep the disclaimer in every pack.

## Layout

`src/attest/`: `rules.py`, `evidence.py`, `checkers.py`, `evaluate.py`, `ledger.py`, `pack.py`,
`cli.py`, `citations.py`, `retrieval.py`, `narrator.py`, `evals.py`. `src/attest/web/` holds the
read-only FastAPI demo (`app.py`, templates, local CSS, vendored htmx). `deploy/` holds the Cloud Run
Dockerfile, bootstrap/deploy scripts, smoke check and local Compose; `docs/deploy.md` is the runbook. `tools/` holds tested utilities including `build_report.py`; `docs/report.md` and `docs/report.html` are generated from `evaluation/report.json`. `tests/` mirrors those modules. `golden/mutations.yaml` drives the mutation suite.
`scenarios/demo-bank-cv-screening/` is the reference fictional client.
