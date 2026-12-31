# Deployment: GCP Cloud Run and local Docker Compose

The read-only Attest demo is deployed on **GCP Cloud Run** in `europe-west1` and the same image
runs locally with Docker Compose. No secrets are baked into the image, no model runs inside the
container, and the public path is read-only.

## Live service

| Item | Current value |
| --- | --- |
| Public URL | https://attest-demo-zrwg3yd4wa-ew.a.run.app |
| GCP project | `gcp-tutorials-406708` (number `986757289940`) |
| Region | `europe-west1` |
| Cloud Run service | `attest-demo` |
| Runtime service account | `attest-demo-run@gcp-tutorials-406708.iam.gserviceaccount.com` |
| Deploy service account (GitHub WIF) | `attest-deploy@gcp-tutorials-406708.iam.gserviceaccount.com` |
| Image | `europe-west1-docker.pkg.dev/gcp-tutorials-406708/attest/attest-demo:<git-sha>` |
| Scaling | min instances 0, max instances 1, concurrency 40, timeout 60 s |
| Resources | 1 vCPU, 512 MiB memory, no GPU, no local model |
| Billing guard | monthly budget `attest-demo-monthly-budget`: 5 CHF, alerts at 50%, 90% and 100% |
| Narrative mode | `LLM_ENABLED=false` (deterministic stub, zero model spend) |
| Health endpoint | `/health` (`/healthz` is intercepted by the Cloud Run frontend and must not be used) |

The service is public (`allUsers` has `roles/run.invoker`). The image runs as UID/GID `10001`,
with a read-only root filesystem on Cloud Run and local Compose, no added capabilities and
`no-new-privileges`. Only `/tmp` is writable (uvicorn/LLM usage file); the ledger and demo
scenario are baked read-only at image build.

### Cost ceiling and constraints

- Cloud Run scale-to-zero with `--max-instances=1`, 1 vCPU and 512 MiB puts a hard structural
  ceiling on compute: at most one instance can exist for the service. The public demo needs no
  model call because the stub narrator is the default; `cost_usd_per_pack` is 0.
- The billing budget is an alert, not an automatic cap. Billing admins receive email alerts at
  50%, 90% and 100% of 5 CHF; the console budget is visible at
  `Billing > Budgets & alerts`. If a hosted model is enabled through repository variables, the
  token guards (`LLM_MAX_TOKENS_PER_RUN=6000`, `LLM_MAX_TOKENS_PER_DAY=30000`) and the provider
  quota/billing limits are the cost controls; keep the budget alert low and add a Pub/Sub budget
  automation before enabling paid inference at scale.
- The container is read-only outside `/tmp`; it never writes to the repository or to disk except
  `/tmp/llm_usage.json` when hosted narration is enabled. The ledger is pre-built in the image
  from the deterministic demo pack (`entry_hash c143e99d92a929c8fb13e9114f885c917b84c354e57f63f63f2eb25963817c7a`).
- Hosted inference, if enabled, is any OpenAI-compatible `/chat/completions` API
  (`LLM_BASE_URL`, `LLM_MODEL`) with the key supplied at runtime from Secret Manager; there is no
  local model in the container. The key is not present in the repository or image. To enable it:
  create `attest-llm-api-key` in Secret Manager (the bootstrap script does it when
  `LLM_API_KEY` is exported, never echoed), then deploy with `LLM_ENABLED=true` or set the
  GitHub repository variable `ATTEST_LLM_ENABLED=true`. Without the secret the service stays on
  the stub narrator and makes no outbound inference call.

## One-time GCP bootstrap

```bash
export PROJECT_ID=gcp-tutorials-406708
export BILLING_ACCOUNT=011D21-546452-EBD0E2
export REGION=europe-west1
bash deploy/cloudrun/bootstrap.sh
```

`bootstrap.sh` is idempotent. It enables `run`, `artifactregistry`, `secretmanager`,
`iamcredentials`, `iam` and `billingbudgets` APIs; creates the `attest` Docker Artifact Registry
repository; creates the runtime and deploy service accounts; grants only `logging.logWriter` to
the runtime SA, `run.admin` and `artifactregistry.writer` to the deploy SA, and
`iam.serviceAccountUser` on the runtime SA only; lets the Cloud Run service agent pull the image;
creates the GitHub OIDC Workload Identity pool/provider locked to `glaborie/attest` and
`refs/heads/main`; grants the deploy SA access to the optional LLM secret; and creates the
5 CHF monthly budget alert.

Values created in the current project:

- Workload Identity provider: `projects/986757289940/locations/global/workloadIdentityPools/github-attest/providers/github-attest-oidc`
- Pool attribute condition: `assertion.repository == 'glaborie/attest' && assertion.ref == 'refs/heads/main'`
- Runtime SA: `attest-demo-run@gcp-tutorials-406708.iam.gserviceaccount.com`
- Deploy SA: `attest-deploy@gcp-tutorials-406708.iam.gserviceaccount.com`

## Manual deploy

```bash
export PROJECT_ID=gcp-tutorials-406708
bash deploy/cloudrun/deploy.sh
```

`deploy.sh` builds `linux/amd64` from `deploy/cloudrun/Dockerfile`, pushes to Artifact Registry,
deploys Cloud Run with min instances 0 / max instances 1, 1 vCPU / 512 MiB, concurrency 40,
timeout 60 s, `--allow-unauthenticated`, the runtime service account, and the env contract below,
then runs `deploy/cloudrun/smoke.py` against the service URL. Set `SKIP_BUILD=1` to redeploy an
existing image or `SKIP_SMOKE=1` to skip the smoke check.

Environment contract on the Cloud Run service (the image also defaults these):

| Name | Value | Source |
| --- | --- | --- |
| `ATTEST_SCENARIO` | `/app/scenarios/demo-bank-cv-screening` | plain env |
| `ATTEST_RULES` | `/app/rules` | plain env |
| `ATTEST_LEDGER` | `/app/data/ledger.jsonl` | plain env, baked read-only |
| `LLM_ENABLED` | `false` (default) or `true` | deploy env / GitHub variable |
| `LLM_BASE_URL` | OpenAI-compatible base URL (default `https://generativelanguage.googleapis.com/v1beta/openai`) | deploy env / GitHub variable |
| `LLM_MODEL` | model id (default `gemini-2.5-flash`) | deploy env / GitHub variable |
| `LLM_MAX_TOKENS_PER_RUN` | `6000` | plain env |
| `LLM_MAX_TOKENS_PER_DAY` | `30000` | plain env |
| `LLM_USAGE_FILE` | `/tmp/llm_usage.json` | plain env |
| `LLM_API_KEY` | Secret Manager `attest-llm-api-key:latest` when the secret exists | `--set-secrets` |

Do not set `PORT` in Cloud Run env vars: Cloud Run reserves it and injects it automatically. The
container listens on `${PORT:-8080}`. Prefer `/health` over `/healthz` for the same reason: the
frontend answers `/healthz` itself with a 404.

## GitHub Actions with Workload Identity Federation

`.github/workflows/deploy.yml` runs on pushes to `main` touching product/deploy paths and on
manual `workflow_dispatch`. It authenticates with `google-github-actions/auth@v2` using the WIF
provider and deploy SA above, with only `contents: read` and `id-token: write`; it uses no stored
JSON key and no repository secret. It builds with Buildx, pushes the `git.sha` tag, deploys with
the same Cloud Run flags, prints the URL, and runs the smoke check. Optional repository variables
`ATTEST_LLM_ENABLED`, `ATTEST_LLM_BASE_URL`, `ATTEST_LLM_MODEL` override the defaults; keep
`ATTEST_LLM_ENABLED` unset/false for the zero-cost stub demo.

## Local Docker Compose

```bash
docker compose -f deploy/docker-compose.yml up --build
# open http://127.0.0.1:8000
docker compose -f deploy/docker-compose.yml down
```

The same image is built from `deploy/cloudrun/Dockerfile` and runs with
`read_only: true`, `cap_drop: ALL`, `no-new-privileges`, and a `/tmp` tmpfs. `HOST_PORT` defaults
to 8000. The ledger and scenario are baked into the image, so the local page shows the same 39
obligations, counts, narrative and ledger hash as production. Hosted narration is off by default
(`LLM_ENABLED=false`); to exercise it locally, export `LLM_ENABLED=true`, `LLM_BASE_URL`,
`LLM_MODEL`, `LLM_API_KEY` in your shell (never commit `.env`), or leave it off and use the stub.
The Compose health check uses `/health`.

## Optional Kubernetes (k3d/k3s)

An optional local Kubernetes path lives in `deploy/k8s/`: Deployment, Service, Ingress and
ConfigMap for the same image, with an optional Secret ref for hosted inference and no secret
values in the repo. It is independent of the GCP Cloud Run path; see `deploy/k8s/README.md` for
cluster creation, image import, apply, port-forward, smoke check and teardown. Verified on k3d:
the port-forwarded service passed `smoke.py` with 39 obligations, counts 10/18/0/7/4 and ledger
hash `c143e99d92a929c8fb13e9114f885c917b84c354e57f63f63f2eb25963817c7a`; the Traefik ingress
served `/health` for `attest.localhost`.

## Optional Azure Container Apps parity (emulator-validated only)

`deploy/azure/` holds an optional Azure Container Apps Bicep parity path for the same image. It
is **emulator-validated only** against the local `floci-az` emulator and is not deployed to
Azure; there is no real Azure subscription and no claim of an Azure deployment. The validation
script refuses non-local or non-floci clouds, asserts the ARM resource shape and cleans up after
itself. See `deploy/azure/README.md` for the runbook and exactly what the emulator cannot prove
(RBAC enforcement, Entra validation, ingress/TLS and real container execution), and
[ADR 0007](adr/0007-azure-container-apps-emulator-parity.md) for the decision.

## Smoke check

```bash
python3 deploy/cloudrun/smoke.py https://attest-demo-zrwg3yd4wa-ew.a.run.app
```

The smoke script waits up to 60 seconds for scale-to-zero startup and then asserts:

- `/health`: `ok=true`, pack `attest-demo-bank-cv-screening-9007cb43`, 39 obligations, ledger verified
- `/`: total 39, counts 10 proven / 18 attested / 0 gap / 7 missing / 4 not applicable, "Chain verified",
  fictional client and disclaimer, obligation content
- `/download/ledger.json`: available, verified, entry hash matching the deterministic ledger hash
- `/download/pack.json`: pack id, content digest, 39 findings, every summary count, verified ledger block

Last verified live: the service returned the expected counts, ledger hash and clock; `smoke.py`
completed in 0.57 s once revision `attest-demo-00002-rgm` was ready. The smoke script's window is
60 seconds, covering a cold start after scale-to-zero.

## Rollback and operations

```bash
gcloud run revisions list --service=attest-demo --region=europe-west1 --project=gcp-tutorials-406708
gcloud run services update-traffic attest-demo --region=europe-west1 --to-revisions=REVISION=100
```

Images are tagged by commit; redeploying an older tag with `TAG=<old-sha> SKIP_BUILD=1
deploy/cloudrun/deploy.sh` is the image rollback path. Logs are in Cloud Logging
(`resource.type=cloud_run_revision`, service `attest-demo`). The runtime SA has only
`logging.logWriter` plus secret accessor on `attest-llm-api-key` when that secret exists; the
deploy SA has `run.admin`, `artifactregistry.writer` and `serviceAccountUser` on the runtime SA
only, and workload identity binding is restricted to the repository and `main`.

## Human review

Deployment, billing, IAM and the public invoker policy were reviewed with the owner before going
live. Any change to `--max-instances`, budget amount, IAM grants, the Secret Manager secret or
`--allow-unauthenticated` needs human approval per `AGENTS.md`.
