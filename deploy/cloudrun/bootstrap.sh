#!/usr/bin/env bash
# One-time (idempotent) GCP setup for the Attest public demo:
# APIs, Artifact Registry repo, runtime and deploy service accounts, GitHub OIDC
# Workload Identity Federation (no long-lived keys), optional LLM secret binding,
# and a monthly billing budget alert.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-europe-west1}"
REPO="${REPO:-attest}"
SERVICE="${SERVICE:-attest-demo}"
RUNTIME_SA_NAME="${RUNTIME_SA_NAME:-attest-demo-run}"
DEPLOY_SA_NAME="${DEPLOY_SA_NAME:-attest-deploy}"
SECRET_NAME="${SECRET_NAME:-attest-llm-api-key}"
POOL="${POOL:-github-attest}"
PROVIDER="${PROVIDER:-github-attest-oidc}"
GITHUB_REPO="${GITHUB_REPO:-glaborie/attest}"
GITHUB_REF_CONDITION="${GITHUB_REF_CONDITION:-refs/heads/main}"
BILLING_ACCOUNT="${BILLING_ACCOUNT:-}"
BUDGET_NAME="${BUDGET_NAME:-attest-demo-monthly-budget}"
BUDGET_AMOUNT="${BUDGET_AMOUNT:-5}"

gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  iamcredentials.googleapis.com \
  iam.googleapis.com \
  billingbudgets.googleapis.com \
  --project="$PROJECT_ID" >/dev/null

PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
DEPLOY_SA="${DEPLOY_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
SERVICE_AGENT="service-${PROJECT_NUMBER}@serverless-robot-prod.iam.gserviceaccount.com"

ensure_sa() {
  local name="$1" display="$2" email="${1}@${PROJECT_ID}.iam.gserviceaccount.com"
  if ! gcloud iam service-accounts describe "$email" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud iam service-accounts create "$name" --display-name="$display" --project="$PROJECT_ID" >/dev/null
    echo "created service account $email"
  fi
}

ensure_sa "$RUNTIME_SA_NAME" "Attest demo runtime"
ensure_sa "$DEPLOY_SA_NAME" "Attest GitHub deploy"

if ! gcloud artifacts repositories describe "$REPO" \
  --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud artifacts repositories create "$REPO" \
    --repository-format=docker \
    --location="$REGION" \
    --description="Attest demo container images" \
    --project="$PROJECT_ID" >/dev/null
  echo "created Artifact Registry repo $REPO in $REGION"
fi

# Runtime SA: logs only; secret access is granted per-secret below.
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:${RUNTIME_SA}" \
  --role="roles/logging.logWriter" \
  --condition=None >/dev/null

# Cloud Run service agent can pull the image from the demo repo.
gcloud artifacts repositories add-iam-policy-binding "$REPO" \
  --location="$REGION" --project="$PROJECT_ID" \
  --member="serviceAccount:${SERVICE_AGENT}" \
  --role="roles/artifactregistry.reader" >/dev/null

# Deploy SA (used by GitHub Actions through WIF): push images, deploy, actAs runtime SA only.
for role in roles/run.admin roles/artifactregistry.writer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:${DEPLOY_SA}" \
    --role="$role" \
    --condition=None >/dev/null
done
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
  --project="$PROJECT_ID" \
  --member="serviceAccount:${DEPLOY_SA}" \
  --role="roles/iam.serviceAccountUser" >/dev/null

# Optional hosted-inference key: only stored when explicitly provided; never echoed.
if [[ -n "${LLM_API_KEY:-}" ]]; then
  if ! gcloud secrets describe "$SECRET_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud secrets create "$SECRET_NAME" \
      --replication-policy=automatic --project="$PROJECT_ID" >/dev/null
  fi
  printf '%s' "$LLM_API_KEY" | gcloud secrets versions add "$SECRET_NAME" \
    --data-file=- --project="$PROJECT_ID" >/dev/null
  echo "stored new version of secret $SECRET_NAME"
fi

if gcloud secrets describe "$SECRET_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
  for sa in "$RUNTIME_SA" "$DEPLOY_SA"; do
    gcloud secrets add-iam-policy-binding "$SECRET_NAME" \
      --project="$PROJECT_ID" \
      --member="serviceAccount:${sa}" \
      --role="roles/secretmanager.secretAccessor" >/dev/null
  done
  gcloud secrets add-iam-policy-binding "$SECRET_NAME" \
    --project="$PROJECT_ID" \
    --member="serviceAccount:${DEPLOY_SA}" \
    --role="roles/secretmanager.viewer" >/dev/null
fi

# GitHub OIDC Workload Identity Federation restricted to the repo and main ref.
if ! gcloud iam workload-identity-pools describe "$POOL" \
  --location=global --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools create "$POOL" \
    --location=global --display-name="GitHub Actions attest" \
    --project="$PROJECT_ID" >/dev/null
  echo "created workload identity pool $POOL"
fi
if ! gcloud iam workload-identity-pools providers describe "$PROVIDER" \
  --location=global --workload-identity-pool="$POOL" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" \
    --location=global --workload-identity-pool="$POOL" \
    --display-name="GitHub OIDC attest" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.actor=assertion.actor,attribute.repository=assertion.repository,attribute.repository_owner=assertion.repository_owner,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository == '${GITHUB_REPO}' && assertion.ref == '${GITHUB_REF_CONDITION}'" \
    --project="$PROJECT_ID" >/dev/null
  echo "created OIDC provider $PROVIDER"
fi
gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --project="$PROJECT_ID" \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${GITHUB_REPO}" \
  --role="roles/iam.workloadIdentityUser" >/dev/null

# Monthly budget alert across the project (alerts to billing admins by default).
if [[ -n "$BILLING_ACCOUNT" ]]; then
  if ! gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" \
    --filter="displayName=${BUDGET_NAME}" --format="value(name)" 2>/dev/null | grep -q .; then
    gcloud billing budgets create \
      --billing-account="$BILLING_ACCOUNT" \
      --display-name="$BUDGET_NAME" \
      --budget-amount="$BUDGET_AMOUNT" \
      --filter-projects="projects/${PROJECT_ID}" \
      --threshold-rule=percent=0.5 \
      --threshold-rule=percent=0.9 \
      --threshold-rule=percent=1.0 >/dev/null
    echo "created billing budget $BUDGET_NAME (${BUDGET_AMOUNT} USD equivalent, 50/90/100% alerts)"
  fi
else
  echo "WARNING: BILLING_ACCOUNT not set; skipped billing budget" >&2
fi

echo "bootstrap complete"
echo "  runtime service account: ${RUNTIME_SA}"
echo "  deploy service account:  ${DEPLOY_SA}"
echo "  workload identity provider: projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/providers/${PROVIDER}"
echo "  image path: ${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${SERVICE}"
