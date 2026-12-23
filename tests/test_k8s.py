from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
K8S = ROOT / "deploy" / "k8s"


def _load(name: str) -> dict[str, Any]:
    return yaml.safe_load((K8S / name).read_text(encoding="utf-8"))


def test_manifest_kinds_and_image_are_local_and_secret_free() -> None:
    docs = [yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(K8S.glob("*.yaml"))]
    kinds = {doc["kind"] for doc in docs}
    assert kinds == {"ConfigMap", "Deployment", "Service", "Ingress"}
    deployment = _load("deployment.yaml")
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    assert container["image"] == "attest-demo:local"
    assert container["imagePullPolicy"] == "IfNotPresent"
    for path in K8S.glob("*.yaml"):
        text = path.read_text(encoding="utf-8").lower()
        assert "api_key:" not in text
    assert not (K8S / "secret.yaml").exists()


def test_configmap_matches_compose_env_contract() -> None:
    data = _load("configmap.yaml")["data"]
    assert data == {
        "PORT": "8080",
        "ATTEST_SCENARIO": "/app/scenarios/demo-bank-cv-screening",
        "ATTEST_RULES": "/app/rules",
        "ATTEST_LEDGER": "/app/data/ledger.jsonl",
        "LLM_ENABLED": "false",
        "LLM_BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai",
        "LLM_MODEL": "gemini-2.5-flash",
        "LLM_MAX_TOKENS_PER_RUN": "6000",
        "LLM_MAX_TOKENS_PER_DAY": "30000",
        "LLM_USAGE_FILE": "/tmp/llm_usage.json",
    }


def test_deployment_is_hardened_probed_and_uses_optional_secret() -> None:
    deployment = _load("deployment.yaml")
    spec = deployment["spec"]
    assert spec["replicas"] == 1
    assert spec["selector"]["matchLabels"] == {"app": "attest-demo"}
    pod = spec["template"]["spec"]
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert pod["securityContext"]["runAsUser"] == 10001
    assert pod["securityContext"]["runAsGroup"] == 10001
    assert pod["securityContext"]["seccompProfile"]["type"] == "RuntimeDefault"
    container = pod["containers"][0]
    assert container["envFrom"] == [{"configMapRef": {"name": "attest-demo-config"}}]
    api_key = next(env for env in container["env"] if env["name"] == "LLM_API_KEY")
    assert api_key["valueFrom"]["secretKeyRef"] == {
        "name": "attest-demo-secrets",
        "key": "llm-api-key",
        "optional": True,
    }
    assert "value" not in api_key
    for probe in ("readinessProbe", "livenessProbe"):
        assert container[probe]["httpGet"] == {"path": "/health", "port": "http"}
    assert container["resources"]["limits"] == {"cpu": "1", "memory": "512Mi"}
    security = container["securityContext"]
    assert security["allowPrivilegeEscalation"] is False
    assert security["readOnlyRootFilesystem"] is True
    assert security["capabilities"]["drop"] == ["ALL"]
    mount = container["volumeMounts"][0]
    assert mount["mountPath"] == "/tmp"
    volume = pod["volumes"][0]
    assert volume["emptyDir"] == {"medium": "Memory", "sizeLimit": "64Mi"}
    assert container["ports"][0]["containerPort"] == 8080


def test_service_and_ingress_target_the_deployment() -> None:
    deployment = _load("deployment.yaml")
    labels = deployment["spec"]["template"]["metadata"]["labels"]
    service = _load("service.yaml")
    assert service["spec"]["selector"] == labels
    assert service["spec"]["type"] == "ClusterIP"
    assert service["spec"]["ports"] == [
        {"name": "http", "port": 80, "targetPort": "http", "protocol": "TCP"}
    ]
    ingress = _load("ingress.yaml")
    assert ingress["spec"]["ingressClassName"] == "traefik"
    rule = ingress["spec"]["rules"][0]
    assert rule["host"] == "attest.localhost"
    path = rule["http"]["paths"][0]
    assert path["path"] == "/"
    assert path["pathType"] == "Prefix"
    assert path["backend"]["service"] == {"name": "attest-demo", "port": {"name": "http"}}


def test_runbook_covers_optional_k8s_lifecycle_and_smoke() -> None:
    text = (K8S / "README.md").read_text(encoding="utf-8")
    for needle in (
        "optional",
        "k3d cluster create attest-demo",
        "docker build -f deploy/cloudrun/Dockerfile -t attest-demo:local .",
        "k3d image import attest-demo:local -c attest-demo",
        "kubectl apply -f deploy/k8s/",
        "kubectl rollout status deployment/attest-demo",
        "kubectl port-forward service/attest-demo 8080:80",
        "python3 deploy/cloudrun/smoke.py http://127.0.0.1:8080",
        "10 proven / 18 attested / 0 gap /",
        "c143e99d92a929c8fb13e9114f885c917b84c354e57f63f63f2eb25963817c7a",
        "kubectl delete -f deploy/k8s/",
        "k3d cluster delete attest-demo",
        "No secret values",
        "LLM_ENABLED=false",
    ):
        assert needle in text, needle
    deploy_doc = (ROOT / "docs" / "deploy.md").read_text(encoding="utf-8")
    assert "Optional Kubernetes (k3d/k3s)" in deploy_doc
    assert "deploy/k8s/README.md" in deploy_doc
    assert "independent of the GCP Cloud Run path" in deploy_doc
