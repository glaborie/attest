# Working workflow

## Issue tracking

Progress lives in GitHub Issues with labels `week-1`, `week-2`, `week-3`, `optional` and
`needs-human-review`. Every branch and PR references an issue. Close issues from the PR body
(`Closes #N`) or manually when the acceptance criteria are met.

## Worktrees and branches

- One worktree per task, created from `origin/main`:
  `git worktree add ../attest-<topic> -b feat/<topic> origin/main`.
- Branch prefixes: `feat/`, `fix/`, `docs/`, `chore/`. Delete the worktree and branch after merge
  (`git worktree remove ../attest-<topic>`).

## Pull requests

- Every change reaches `main` through a PR. `main` is protected: PR required, checks `test` and
  `sast` required (plus `codecov/patch`; `codecov/project` only where the Codecov plan posts it), linear
  history, no force pushes or deletions.
- No approving review is required by branch protection. A PR may be merged once CI is green, unless
  one of the human-review triggers in `AGENTS.md` applies; then label it `needs-human-review` and
  wait for Guillaume.
- Squash merge by default; PR title in imperative mood; body states what changed, why, and how it
  was verified.

## Parallel agents with Orca or T3 Code

Both Orca and T3 Code run each task in its own git worktree; Attest turns that into a safe concurrent
workflow through GitHub issues:

1. **Plan as issues.** Each issue is one shippable slice with acceptance criteria, a `touches:` list
   of paths, and `Depends on` lines. Labels: `week-1`, `week-2`, `week-3`, `optional`, `area:*`,
   `agent-ready`, `in-progress`, `blocked`, `needs-human-review`.
2. **Dispatch.** Start one Orca workspace or T3 Code thread per issue using a new worktree, not the
   current checkout. The first thing the agent does is claim the issue (`in-progress`, assignee,
   comment with branch and worktree path), then verify `git status` and `git log -1`.
3. **Parallel limits.** At most three agents in flight. Only issues with label `agent-ready` and no
   `blocked` label may start. One open issue per path in its `touches:` list; shared files go through
   an `area:shared` PR one at a time.
4. **Integration.** Agents open PRs that close their issue; the integrator (Guillaume or a designated
   merge agent) checks CI, rebases, merges, removes the `in-progress` label and closes the worktree.
   Conflicting PRs are never resolved by editing another agent's branch; the later PR rebases.
5. **Shared resources.** Worktrees do not isolate ports, databases or container names. Tests use
   temporary directories and ephemeral ports; any compose project is named `attest-<issue>-*`.
6. **Handoffs.** All state that must survive a thread is in the issue or PR: what was tried, open
   questions, next step. Orchestrator history is never the source of truth.

Suggested split for the remaining Attest work:

| Issue | Scope | Touches | Depends on |
| --- | --- | --- | --- |
| Golden obligation questions | `golden/obligation_questions.jsonl`, retrieval tests | `golden/**`, new test file | base |
| Retrieval layer | FTS5 retrieval module and its tests | new `src/attest/retrieval.py`, new test | golden questions |
| Citation validator | claim-to-rule/evidence validation and tests | new `src/attest/citations.py`, new test | retrieval |
| Narrative agent | OpenAI-compatible client plus offline stub | new `src/attest/narrator.py` | citation validator |
| Eval runner | metrics and `evaluation/report.json` | new `src/attest/evals.py`, `evaluation/**` | citation validator |
| Demo UI | FastAPI + HTMX single-scenario page | new `src/attest/web/**`, templates, tests | retrieval |
| Public deploy | Cloud Run, budget cap | `deploy/**`, workflow (human review) | demo UI |
| Report and write-up | report page, README case study, post | `docs/report.md`, README | eval runner, deploy |

## Self-improvement loop

1. **During a PR:** any non-obvious finding goes into `lessons/lessons.jsonl` via
   `uv run python tools/lessons.py add`. The PR template has a checkbox; a missing lesson needs a
   stated reason. `LESSONS.md` is regenerated in the same PR.
2. **Tools:** repeated manual checks become scripts under `tools/`, tested in `tests/` and invoked
   from `make check` and CI. The tools table in `tools/README.md` stays current.
3. **Skills:** a procedure that has worked twice becomes `skills/<name>/SKILL.md` following
   `skills/README.md`. Parallel agents load the relevant skill before acting.
4. **Weekly and milestone review:** read `LESSONS.md`, merge duplicates, promote recurring items to
   tools or skills, and record the review in the milestone issue.

## CI pipeline (minimum)

| Job | What it enforces |
| --- | --- |
| `test` | ruff lint and format, mypy, rule-pack schema validation, lessons ledger check, offline evaluation gate (`python -m attest.evals --check`), pytest with coverage floor, demo pack and ledger verification, Codecov upload (tokenless via GitHub OIDC) |
| `sast` | Bandit static analysis of `src/`, `pip-audit` on the locked environment |
| `dependency-review` | PRs only: fails on high or critical known vulnerabilities in dependency changes |
| CodeQL | `python` and `actions` analysis, uploaded to GitHub code scanning |
| Dependabot | weekly `uv` and GitHub Actions update PRs |
| Codecov | patch target 90%, tokenless OIDC upload from `test`, PR comment and `codecov/patch` check required; project target stays configured but project checks depend on the Codecov org plan |
| GitHub native | secret scanning and push protection enabled on the repository |

## Documentation duties

- `README.md`: public entry point; quickstart, status, repo map, security gates.
- `AGENTS.md`: binding rules for coding agents; kept short and enforceable.
- `docs/scope.md`: dated plan, definition of done, cut order, decisions.
- `docs/adr/`: every architectural or process decision that is hard to reverse.
- If a command, status meaning, or layout changes, the same PR updates the docs.
