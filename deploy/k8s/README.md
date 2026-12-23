# Optional: Kubernetes manifests for the demo (k3d/k3s)

This local Kubernetes path is optional and independent of the GCP Cloud Run deployment. It runs
the same read-only image built from `deploy/cloudrun/Dockerfile` on a local k3d or k3s cluster.

| Manifest | Purpose |
| --- | --- |
| `configmap.yaml` | Non-secret env contract: `PORT`, baked scenario/rules/ledger paths, `LLM_ENABLED=false`, default provider/model and token budgets |
| `deployment.yaml` | One replica, non-root UID 10001, read-only root filesystem, dropped capabilities, `/tmp` memory emptyDir, `/health` readiness and liveness probes, 1 CPU / 512 MiB limit; optional `LLM_API_KEY` Secret ref |
| `service.yaml` | ClusterIP service on port 80 targeting the container `http` port 8080 |
| `ingress.yaml` | Optional Traefik ingress for `attest.localhost` (k3d default ingress class) |

No secret values are stored in the repository. The Deployment reads `llm-api-key` from the
optional Secret `attest-demo-secrets`; when `LLM_ENABLED=false` the stub narrator runs with no
secret at all.

## Run on k3d

Prerequisites: Docker, k3d, kubectl and python3.

```bash
# 1. Create the cluster and build/import the same image as Cloud Run
k3d cluster create attest-demo
docker build -f deploy/cloudrun/Dockerfile -t attest-demo:local .
k3d image import attest-demo:local -c attest-demo

# 2. Apply the manifests and wait for rollout
kubectl apply -f deploy/k8s/
kubectl rollout status deployment/attest-demo

# 3. Expose the service locally (keep this terminal open)
kubectl port-forward service/attest-demo 8080:80
# open http://127.0.0.1:8080
```

`kubectl apply -f deploy/k8s/` applies `configmap.yaml`, `deployment.yaml`, `service.yaml` and
`ingress.yaml`; this README is ignored. On k3s, use `kubectl` the same way with the built image
made available to the cluster's container runtime.

The ingress is optional. With k3d's default Traefik ingress and port 80 exposed on localhost:

```bash
curl -H 'Host: attest.localhost' http://127.0.0.1/health
```

## Smoke check

With the port-forward running in another terminal:

```bash
python3 deploy/cloudrun/smoke.py http://127.0.0.1:8080
```

The same smoke script used for Cloud Run waits up to 60 seconds and asserts the `/health` pack id
`attest-demo-bank-cv-screening-9007cb43`, 39 obligations, counts 10 proven / 18 attested / 0 gap /
7 missing / 4 not applicable, fictional client and disclaimer, and the deterministic ledger hash
`c143e99d92a929c8fb13e9114f885c917b84c354e57f63f63f2eb25963817c7a`.

## Optional hosted inference

Keep the deterministic stub (default) unless you deliberately want hosted narration. To enable it
without putting the key in the repo:

```bash
export LLM_API_KEY=...  # never commit this value
kubectl create secret generic attest-demo-secrets --from-literal=llm-api-key="$LLM_API_KEY"
kubectl patch configmap attest-demo-config --type merge -p '{"data":{"LLM_ENABLED":"true"}}'
kubectl rollout restart deployment/attest-demo
```

Override `LLM_BASE_URL`, `LLM_MODEL`, `LLM_MAX_TOKENS_PER_RUN` or `LLM_MAX_TOKENS_PER_DAY` in
`configmap.yaml` or with a `kubectl patch` when needed, then restart the deployment. Set
`LLM_ENABLED=false` to return to the zero-cost stub.

## Teardown

```bash
kubectl delete -f deploy/k8s/
kubectl delete secret attest-demo-secrets --ignore-not-found
k3d cluster delete attest-demo
```
