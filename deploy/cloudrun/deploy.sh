#!/usr/bin/env bash
# Build, push and deploy the read-only Attest demo to Cloud Run, then smoke test it.
# Run deploy/cloudrun/bootstrap.sh once per project before the first deploy.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"

PROJECT_ID="${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-europe-west1}"
REPO="${REPO:-attest}"
SERVICE="${SERVICE:-attest-demo}"
IMAGE_NAME="${IMAGE_NAME:-attest-demo}"
RUNTIME_SA_NAME="${RUNTIME_SA_NAME:-attest-demo-run}"
SECRET_NAME="${SECRET_NAME:-attest-llm-api-key}"
LLM_ENABLED="${LLM_ENABLED:-false}"
LLM_BASE_URL="${LLM_BASE_URL:-https://generativelanguage.googleapis.com/v1beta/openai}"
LLM_MODEL="${LLM_MODEL:-gemini-2.5-flash}"
LLM_MAX_TOKENS_PER_RUN="${LLM_MAX_TOKENS_PER_RUN:-6000}"
LLM_MAX_TOKENS_PER_DAY="${LLM_MAX_TOKENS_PER_DAY:-30000}"
MIN_INSTANCES="${MIN_INSTANCES:-0}"
MAX_INSTANCES="${MAX_INSTANCES:-1}"
CPU="${CPU:-1}"
MEMORY="${MEMORY:-512Mi}"
CONCURRENCY="${CONCURRENCY:-40}"
TAG="${TAG:-$(git -C "$ROOT_DIR" rev-parse --short=12 HEAD 2>/dev/null || date +%Y%m%d%H%M%S)}"
SKIP_BUILD="${SKIP_BUILD:-0}"
SKIP_SMOKE="${SKIP_SMOKE:-0}"

RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${IMAGE_NAME}:${TAG}"

if [[ -n "${LLM_API_KEY:-}" ]]; then
  if ! gcloud secrets describe "$SECRET_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud secrets create "$SECRET_NAME" --replication-policy=automatic --project="$PROJECT_ID" >/dev/null
  fi
  printf '%s' "$LLM_API_KEY" | gcloud secrets versions add "$SECRET_NAME" \
    --data-file=- --project="$PROJECT_ID" >/dev/null
  echo "stored new version of secret $SECRET_NAME"
fi

SECRET_ARGS=()
if gcloud secrets describe "$SECRET_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud secrets add-iam-policy-binding "$SECRET_NAME" \
    --project="$PROJECT_ID" \
    --member="serviceAccount:${RUNTIME_SA}" \
    --role="roles/secretmanager.secretAccessor" >/dev/null
  SECRET_ARGS=(--set-secrets "LLM_API_KEY=${SECRET_NAME}:latest")
fi
if [[ "$LLM_ENABLED" == "true" && ${#SECRET_ARGS[@]} -eq 0 ]]; then
  echo "LLM_ENABLED=true requires LLM_API_KEY or an existing secret ${SECRET_NAME}" >&2
  exit 1
fi

if [[ "$SKIP_BUILD" != "1" ]]; then
  gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet >/dev/null
  docker build --platform linux/amd64 \
    -f "${SCRIPT_DIR}/Dockerfile" \
    -t "$IMAGE" "$ROOT_DIR"
  docker push "$IMAGE"
fi

ENV_VARS="ATTEST_SCENARIO=/app/scenarios/demo-bank-cv-screening,ATTEST_RULES=/app/rules,ATTEST_LEDGER=/app/data/ledger.jsonl,LLM_ENABLED=${LLM_ENABLED},LLM_BASE_URL=${LLM_BASE_URL},LLM_MODEL=${LLM_MODEL},LLM_MAX_TOKENS_PER_RUN=${LLM_MAX_TOKENS_PER_RUN},LLM_MAX_TOKENS_PER_DAY=${LLM_MAX_TOKENS_PER_DAY},LLM_USAGE_FILE=/tmp/llm_usage.json"

gcloud run deploy "$SERVICE" \
  --image="$IMAGE" \
  --project="$PROJECT_ID" \
  --region="$REGION" \
  --platform=managed \
  --allow-unauthenticated \
  --min-instances="$MIN_INSTANCES" \
  --max-instances="$MAX_INSTANCES" \
  --cpu="$CPU" \
  --memory="$MEMORY" \
  --concurrency="$CONCURRENCY" \
  --timeout=60 \
  --port=8080 \
  --service-account="$RUNTIME_SA" \
  --labels="app=attest,demo=read-only" \
  --set-env-vars="$ENV_VARS" \
  "${SECRET_ARGS[@]}" \
  --quiet >/dev/null

URL="$(gcloud run services describe "$SERVICE" \
  --project="$PROJECT_ID" --region="$REGION" --format='value(status.url)')"
echo "deployed: $URL"

if [[ "$SKIP_SMOKE" != "1" ]]; then
  python3 "${SCRIPT_DIR}/smoke.py" "$URL"
fi
