# ADR 0005: Hosting: GCP Cloud Run first, local Docker Compose fallback, Kubernetes optional

Status: accepted (2026-12-18). Supersedes ADR 0003 (2026-12-17).

## Context

The demo needs a public URL a stranger can open in under two minutes, reproducible offline review, and near-zero cash cost. The local host has no real Azure subscription: `az account list` exposes only the floci-az emulator, which stores RBAC assignments without enforcing them, disables Entra token validation and mocks container services. An "Azure deployment" therefore could not be claimed honestly.

The GCP project `gcp-tutorials-406708` is already available with billing, Artifact Registry and Cloud Run APIs enabled. The hosting path was built and exercised in issue #8: Cloud Run service `attest-demo` in `europe-west1`, live at https://attest-demo-zrwg3yd4wa-ew.a.run.app, with the same container image running locally under Docker Compose. The path uses Workload Identity Federation for GitHub Actions and a 5 CHF monthly budget alert.

ADR 0003 left the decision conditional: if a real Azure pay-as-you-go subscription appeared before week 3, the target would flip to Azure Container Apps. No such subscription was added; the decision is now settled instead of conditional.

## Decision

1. **Primary public demo: GCP Cloud Run.** One read-only service (`attest-demo`) in `europe-west1`, project `gcp-tutorials-406708`, running the demo image built from `deploy/cloudrun/Dockerfile`:
   - min instances 0, max instances 1, 1 vCPU, 512 MiB memory, concurrency 40, timeout 60 s;
   - public invoker (`--allow-unauthenticated`) because the artefact is a public read-only demo;
   - least-privilege runtime service account (`attest-demo-run@...`, logging only plus Secret Manager accessor for the optional LLM secret).
2. **No secrets in the image or repository.** The container is a multi-stage build running as non-root UID/GID 10001. Optional hosted inference uses `LLM_API_KEY` from Secret Manager `attest-llm-api-key:latest`; it is bound only when the secret exists. Cloud Run uses its own injected `PORT` and the application health route is `/health` because the frontend intercepts `/healthz`; both traps are documented in `docs/deploy.md` and kept in tests.
3. **Deployment from GitHub Actions uses Workload Identity Federation only.** `.github/workflows/deploy.yml` requests `id-token: write`, authenticates with the WIF provider restricted to `glaborie/attest` and `refs/heads/main`, uses the deploy service account with `run.admin`, `artifactregistry.writer` and `serviceAccountUser` only on the runtime service account, and stores no long-lived JSON keys. It deploys the `git.sha` image and runs the live smoke check.
4. **Cost controls are structural and alerting.** Max instances 1, 1 vCPU, 512 MiB, scale-to-zero, a deterministic stub narrator with no model spend, and a monthly project budget `attest-demo-monthly-budget` of 5 CHF with 50/90/100% alerts. The budget alert is an alert, not an automatic stop; the single-instance cap is the hard compute ceiling. Enabling paid inference is a separate, human-reviewed change.
5. **Local Docker Compose is a first-class fallback.** `deploy/docker-compose.yml` builds the same Dockerfile and serves the same demo at `http://127.0.0.1:8000` (or `HOST_PORT`), with read-only root, `cap_drop: ALL`, `no-new-privileges`, a `/tmp` tmpfs and a `/health` check. The smoke check was verified locally with the same counts and ledger hash as production. Offline review needs no GCP account.
6. **Kubernetes is optional only.** Issue #23 may add k3d/k3s manifests under `deploy/k8s/` with a short runbook; they are not a dependency for the public demo, release v0.1.0, CI or evaluation, and must not alter the Cloud Run path. If built, they use the same image, ConfigMap/Secret references for inference env and resource limits, and a smoke check against the cluster endpoint.
7. **Azure Container Apps remains optional parity only.** Issue #11 may add Bicep validated against floci-az, labelled emulator-validated only; there is no Azure subscription and no Azure deployment claim. ADR 0003's conditional flip is closed by this ADR.
8. **Change control.** Deployment, billing, IAM, public invoker and secret changes stay human-reviewed per `AGENTS.md`. Changing instance caps, budget amount or IAM grants requires a new decision or an approved human-reviewed PR. `docs/deploy.md` is the runbook and source of truth for live values.

The inference choice is recorded separately in ADR 0006.

## Alternatives considered

- **Local Docker only.** Rejected as the primary target: a public URL is the point of the artefact, and the live demo is what makes it client-shaped rather than a repository tour. Compose is kept as the equal-quality offline path.
- **Kubernetes first.** Rejected: a cluster adds operations and credentials for no additional proof; manifests are optional parity.
- **Azure Container Apps.** Rejected as the primary target for now: only the floci-az emulator is available, which cannot prove RBAC enforcement, Entra validation, ingress or TLS. Keeping Bicep as optional emulator-validated parity preserves the comparison without overclaiming.
- **Hard billing cap via Pub/Sub automation.** Deferred: for a zero-spend stub demo with max one instance, the structural cap plus budget alerts is proportionate; a billing-disable automation can be added before enabling paid inference.

## Consequences

- The public URL and local Compose path run the same image and expose the same deterministic pack, counts and ledger hash.
- GitHub Actions deploys without stored cloud credentials, and production and local review stay reproducible offline.
- The demo cannot scale beyond one instance by configuration, and the 5 CHF alert is not a hard stop; that trade-off is accepted because the stub narrator makes model spend zero by default.
- The Azure gap noted in candidate feedback is not closed by this project; it remains an explicit optional parity item (#11), not a claim.
- Kubernetes manifests remain optional (#23) and do not block v0.1.0.
- Operational quirks (`PORT` injection, `/healthz` interception) and the exact live values live in `docs/deploy.md` and are enforced by tests in `tests/test_deploy.py`.
