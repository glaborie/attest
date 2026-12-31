#!/usr/bin/env bash
# Emulator-validated only: compile deploy/azure/main.bicep and deploy it to the local
# floci-az emulator. Refuses to run unless the endpoint is localhost and the az cloud is
# floci-az, then removes the temporary resource group and resources it created.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
AZURE_DIR="$ROOT/deploy/azure"
PARAMETERS_FILE="${PARAMETERS_FILE:-$AZURE_DIR/main.parameters.json}"
RESOURCE_GROUP="${RESOURCE_GROUP:-attest-az-validate-$$}"
DEPLOYMENT_NAME="${DEPLOYMENT_NAME:-attest-demo-bicep}"
TMP_DIR=""
APP_NAME=""
ENV_NAME=""
GROUP_CREATED=0
AZ_EXPORTED=0

cleanup() {
  local code=$?
  trap - EXIT
  if [[ -n "$TMP_DIR" ]]; then
    if [[ "${KEEP_RESOURCES:-0}" != "1" && "$AZ_EXPORTED" == "1" && "$GROUP_CREATED" == "1" ]]; then
      if [[ -n "$APP_NAME" ]]; then
        az containerapp delete --resource-group "$RESOURCE_GROUP" --name "$APP_NAME" --yes -o none >/dev/null 2>&1 || true
      fi
      if [[ -n "$ENV_NAME" ]]; then
        az containerapp env delete --resource-group "$RESOURCE_GROUP" --name "$ENV_NAME" --yes -o none >/dev/null 2>&1 || true
      fi
      az group delete --name "$RESOURCE_GROUP" --yes -o none >/dev/null 2>&1 || true
    fi
    rm -rf "$TMP_DIR"
  fi
  exit "$code"
}
trap cleanup EXIT

for cmd in floci az python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "missing $cmd; this validation is emulator-validated only against local floci-az" >&2
    exit 1
  fi
done

status_json="$(floci az status -o json 2>/dev/null || true)"
printf '%s' "$status_json" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    raise SystemExit("refusing: floci az is not running or not reachable; start it with floci az start")
state = data.get("state")
endpoint = str(data.get("endpoint", ""))
if state != "running":
    raise SystemExit(f"refusing: floci az state is {state!r}, not running; start it with floci az start")
if not endpoint.startswith(("http://localhost:", "https://localhost:", "http://127.0.0.1:", "https://127.0.0.1:")):
    raise SystemExit(f"refusing: floci az endpoint {endpoint!r} is not localhost; emulator-validated only")
print(f"floci az running at {endpoint} (emulator-validated only)")
'

if ! az bicep version >/dev/null 2>&1; then
  echo "Bicep CLI missing; run: az bicep install" >&2
  exit 1
fi

floci az setup >/dev/null
eval "$(floci az env -o text)"
AZ_EXPORTED=1
cloud_name="$(az cloud show --query name -o tsv)"
rm_endpoint="$(az cloud show --query endpoints.resourceManager -o tsv)"
if [[ "$cloud_name" != "floci-az" ]]; then
  echo "refusing: az cloud is '$cloud_name', not floci-az" >&2
  exit 1
fi
case "$rm_endpoint" in
  https://localhost:*|https://127.0.0.1:*|http://localhost:*|http://127.0.0.1:*) ;;
  *)
    echo "refusing: resource manager endpoint '$rm_endpoint' is not localhost" >&2
    exit 1
    ;;
esac

TMP_DIR="$(mktemp -d)"
read -r NAME_PREFIX LOCATION < <(python3 - "$PARAMETERS_FILE" <<'PY'
import json, sys
params = json.load(open(sys.argv[1], encoding="utf-8"))["parameters"]
print(params["namePrefix"]["value"], params["location"]["value"])
PY
)
APP_NAME="$NAME_PREFIX"
ENV_NAME="${NAME_PREFIX}-env"

if az group show --name "$RESOURCE_GROUP" -o none >/dev/null 2>&1; then
  echo "refusing: resource group $RESOURCE_GROUP already exists" >&2
  exit 1
fi
az group create --name "$RESOURCE_GROUP" --location "$LOCATION" -o none
GROUP_CREATED=1

az bicep build --file "$AZURE_DIR/main.bicep" --outfile "$TMP_DIR/main.json"
az deployment group create \
  --name "$DEPLOYMENT_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --template-file "$TMP_DIR/main.json" \
  --parameters "$PARAMETERS_FILE" \
  --only-show-errors \
  -o json >"$TMP_DIR/deployment.json"
az containerapp show --resource-group "$RESOURCE_GROUP" --name "$APP_NAME" -o json >"$TMP_DIR/app.json"

python3 - "$TMP_DIR/deployment.json" "$TMP_DIR/app.json" "$PARAMETERS_FILE" "$RESOURCE_GROUP" <<'PY'
import json
import sys

deployment_path, app_path, parameters_path, resource_group = sys.argv[1:5]
with open(deployment_path, encoding="utf-8") as handle:
    deployment = json.load(handle)
with open(app_path, encoding="utf-8") as handle:
    app = json.load(handle)
with open(parameters_path, encoding="utf-8") as handle:
    parameters = json.load(handle)["parameters"]


def param(name: str, default):
    return parameters.get(name, {}).get("value", default)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"validation failed: {message}")


expected_prefix = param("namePrefix", "attest-demo")
expected_image = param("image", "attest-demo:local")
expected_location = param("location", "westeurope")
expected_llm_enabled = param("llmEnabled", False)

deployment_props = deployment["properties"]
require(
    deployment_props["provisioningState"] == "Succeeded",
    f"deployment state {deployment_props['provisioningState']!r}",
)
outputs = {key: item["value"] for key, item in deployment_props["outputs"].items()}
require(outputs.get("appName") == expected_prefix, "appName output mismatch")
require(outputs.get("environmentName") == f"{expected_prefix}-env", "environmentName mismatch")
require(outputs.get("fqdn", "").endswith(".azurecontainerapps.io"), "emulator fqdn missing")
secure_param = deployment_props["parameters"]["llmApiKey"]
require(secure_param.get("type") == "SecureString", "llmApiKey must stay a secure parameter")
require("value" not in secure_param, "secure llmApiKey value was echoed")

require(app["name"] == expected_prefix, "container app name mismatch")
require(app["location"] == expected_location, "container app location mismatch")
props = app["properties"]
require(props["provisioningState"] == "Succeeded", "container app provisioningState not Succeeded")
require(props["managedEnvironmentId"] == outputs["environmentId"], "managed environment mismatch")
configuration = props["configuration"]
require(configuration["activeRevisionsMode"] == "Single", "activeRevisionsMode mismatch")
ingress = configuration["ingress"]
require(ingress["external"] is True, "ingress must be external")
require(ingress["targetPort"] == 8080, "ingress targetPort must be 8080")
require(ingress["fqdn"] == outputs["fqdn"], "ingress fqdn mismatch")
require(configuration.get("secrets") == [], "no secret values expected without llmApiKey")
template = props["template"]
require(template["scale"]["minReplicas"] == 0, "minReplicas must be 0")
require(template["scale"]["maxReplicas"] == 1, "maxReplicas must be 1")
containers = template["containers"]
require(len(containers) == 1, "expected exactly one container")
container = containers[0]
require(container["name"] == "attest-demo", "container name mismatch")
require(container["image"] == expected_image, "container image mismatch")
resources = container["resources"]
require(resources["cpu"] == 1, "container cpu must be 1")
require(resources["memory"] == "512Mi", "container memory must be 512Mi")
env = {item["name"]: item for item in container["env"]}
expected_env = {
    "PORT": "8080",
    "ATTEST_SCENARIO": "/app/scenarios/demo-bank-cv-screening",
    "ATTEST_RULES": "/app/rules",
    "ATTEST_LEDGER": "/app/data/ledger.jsonl",
    "LLM_ENABLED": "true" if expected_llm_enabled else "false",
    "LLM_BASE_URL": param("llmBaseUrl", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "LLM_MODEL": param("llmModel", "gemini-2.5-flash"),
    "LLM_MAX_TOKENS_PER_RUN": str(param("llmMaxTokensPerRun", 6000)),
    "LLM_MAX_TOKENS_PER_DAY": str(param("llmMaxTokensPerDay", 30000)),
    "LLM_USAGE_FILE": "/tmp/llm_usage.json",
}
for name, value in expected_env.items():
    require(env.get(name, {}).get("value") == value, f"env {name} mismatch")
require("LLM_API_KEY" not in env, "LLM_API_KEY must be absent when llmApiKey is empty")
probes = {probe["type"]: probe for probe in container["probes"]}
require(set(probes) == {"Readiness", "Liveness"}, "expected readiness and liveness probes")
for probe in probes.values():
    http_get = probe["httpGet"]
    require(http_get["path"] == "/health", "probe path must be /health")
    require(http_get["port"] == 8080, "probe port must be 8080")

print("emulator-validated only: Bicep compiled and deployed to floci-az ARM")
print(f"  resource group: {resource_group}")
print(f"  container app: {expected_prefix} image={expected_image}")
print(f"  fqdn (emulator-issued, not a live Azure endpoint): {outputs['fqdn']}")
PY
