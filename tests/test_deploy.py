from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load_smoke() -> Any:
    path = ROOT / "deploy" / "cloudrun" / "smoke.py"
    spec = importlib.util.spec_from_file_location("attest_deploy_smoke", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SMOKE = _load_smoke()

HEALTH = {
    "ok": True,
    "pack_id": SMOKE.EXPECTED_PACK_ID,
    "obligations": 39,
    "ledger_verified": True,
}
LEDGER = {
    "available": True,
    "entries": 1,
    "seq": 1,
    "prev_hash": "0" * 64,
    "entry_hash": SMOKE.EXPECTED_LEDGER_HASH,
    "verified": True,
    "errors": [],
}
PACK = {
    "pack_id": SMOKE.EXPECTED_PACK_ID,
    "content_digest": SMOKE.EXPECTED_DIGEST,
    "findings": [{}] * 39,
    "summary": dict(SMOKE.EXPECTED_COUNTS),
    "ledger": {"verified": True, "entry_hash": SMOKE.EXPECTED_LEDGER_HASH},
}
PAGE = (
    b"<html>Alpenrose Bank AG (fictional) fictional demo client "
    b'id="count-all">39< id="count-proven_by_scan">10< id="count-attested_by_document">18< '
    b'id="count-gap">0< id="count-missing">7< id="count-not_applicable">4< '
    b"Chain verified EU-LOG-001</html>"
)


def ok_fetcher(path: str, timeout: float) -> bytes:
    assert timeout > 0
    path = path.removeprefix("https://demo.test").removeprefix("http://demo.test")
    return {
        "/health": json.dumps(HEALTH).encode(),
        "/": PAGE,
        "/download/ledger.json": json.dumps(LEDGER).encode(),
        "/download/pack.json": json.dumps(PACK).encode(),
    }[path]


def test_check_health_ok_and_failures() -> None:
    health = SMOKE.check_health(json.dumps(HEALTH).encode())
    assert health["obligations"] == 39
    for bad in (
        {**HEALTH, "ok": False},
        {**HEALTH, "pack_id": "wrong"},
        {**HEALTH, "obligations": 38},
        {**HEALTH, "ledger_verified": False},
    ):
        with pytest.raises(AssertionError):
            SMOKE.check_health(json.dumps(bad).encode())


def test_check_page_ok_and_failures() -> None:
    SMOKE.check_page(PAGE)
    text = PAGE.decode()
    for needle in (
        'id="count-all">39<',
        'id="count-missing">7<',
        "Chain verified",
        "Alpenrose Bank AG (fictional)",
        "fictional demo client",
        "EU-LOG-001",
    ):
        with pytest.raises(AssertionError):
            SMOKE.check_page(text.replace(needle, "gone").encode())


def test_check_ledger_ok_and_failures() -> None:
    assert SMOKE.check_ledger(json.dumps(LEDGER).encode())["verified"] is True
    for bad in (
        {**LEDGER, "available": False},
        {**LEDGER, "verified": False},
        {**LEDGER, "entry_hash": "bad"},
        {**LEDGER, "entries": 0},
    ):
        with pytest.raises(AssertionError):
            SMOKE.check_ledger(json.dumps(bad).encode())


def test_check_pack_ok_and_failures() -> None:
    assert SMOKE.check_pack(json.dumps(PACK).encode())["findings"] == [{}] * 39
    for bad in (
        {**PACK, "pack_id": "wrong"},
        {**PACK, "content_digest": "wrong"},
        {**PACK, "findings": []},
        {**PACK, "summary": {**PACK["summary"], "missing": 0}},
        {**PACK, "ledger": {"verified": False}},
    ):
        with pytest.raises(AssertionError):
            SMOKE.check_pack(json.dumps(bad).encode())


def test_run_smoke_retries_cold_start_then_succeeds() -> None:
    calls: list[str] = []
    state = {"health_attempts": 0, "time": 0.0}

    def clock() -> float:
        return state["time"]

    def sleep(seconds: float) -> None:
        state["time"] += max(seconds, 1.0)

    def fetcher(path: str, timeout: float) -> bytes:
        calls.append(path)
        if path.endswith("/health") and state["health_attempts"] < 2:
            state["health_attempts"] += 1
            raise ConnectionError("cold start")
        return ok_fetcher(path, timeout)

    result = SMOKE.run_smoke(
        "https://demo.test/", fetcher=fetcher, clock=clock, sleep=sleep, deadline_s=60
    )
    assert result["url"] == "https://demo.test"
    assert result["obligations"] == 39
    assert result["ledger_hash"] == SMOKE.EXPECTED_LEDGER_HASH
    assert result["elapsed_s"] == 4.0
    assert calls.count("https://demo.test/health") == 3
    assert calls[-1] == "https://demo.test/download/pack.json"


def test_run_smoke_fails_after_deadline() -> None:
    state = {"time": 0.0}

    def clock() -> float:
        return state["time"]

    def sleep(seconds: float) -> None:
        state["time"] += max(seconds, 1.0)

    def fetcher(path: str, timeout: float) -> bytes:
        raise ConnectionError("unreachable")

    with pytest.raises(AssertionError, match="smoke failed within 3s"):
        SMOKE.run_smoke(
            "https://demo.test", fetcher=fetcher, clock=clock, sleep=sleep, deadline_s=3
        )


def test_smoke_fetch_uses_urlopen(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def __init__(self) -> None:
            self.url = ""

        def read(self) -> bytes:
            return b"body"

        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

    seen: dict[str, Any] = {}

    def fake_urlopen(url: str, timeout: float) -> FakeResponse:
        seen["url"] = url
        seen["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(SMOKE.urllib.request, "urlopen", fake_urlopen)
    assert SMOKE.fetch("https://demo.test/health", 7.0) == b"body"
    assert seen == {"url": "https://demo.test/health", "timeout": 7.0}


def test_smoke_main(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert SMOKE.main([]) == 2
    assert "usage: smoke.py BASE_URL" in capsys.readouterr().err
    monkeypatch.setattr(
        SMOKE, "run_smoke", lambda url: {"url": url, "ok": True, "ledger_hash": "abc"}
    )
    assert SMOKE.main(["https://demo.test"]) == 0
    assert '"ledger_hash": "abc"' in capsys.readouterr().out


def test_dockerfile_is_multistage_non_root_and_secret_free() -> None:
    text = (ROOT / "deploy" / "cloudrun" / "Dockerfile").read_text(encoding="utf-8")
    assert "AS builder" in text and "AS runtime" in text
    assert "USER 10001:10001" in text
    assert "useradd --system --uid 10001" in text
    assert "uv sync --frozen --no-dev --no-editable" in text
    assert "attest evaluate" in text
    assert "attest verify-ledger --ledger /app/data/ledger.jsonl" in text
    assert "COPY --from=builder --chown=root:root /app/.venv /app/.venv" in text
    assert "uvicorn attest.web:app --host 0.0.0.0 --port ${PORT:-8080}" in text
    lowered = text.lower()
    assert "llm_api_key" not in lowered
    assert "value_from" not in lowered
    assert "secret" in lowered  # comment states no secrets baked; no COPY .env
    assert "COPY .env" not in text


def test_dockerignore_excludes_git_env_and_dev_files() -> None:
    lines = {
        line.strip()
        for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for expected in (".git", ".env", ".env.*", "!.env.example", "tests", "docs", "build"):
        assert expected in lines


def test_compose_is_read_only_non_privileged_and_optional_llm() -> None:
    data = yaml.safe_load((ROOT / "deploy" / "docker-compose.yml").read_text(encoding="utf-8"))
    service = data["services"]["attest"]
    assert service["build"] == {
        "context": "..",
        "dockerfile": "deploy/cloudrun/Dockerfile",
    }
    assert service["ports"] == ["${HOST_PORT:-8000}:8080"]
    assert service["read_only"] is True
    assert "ALL" in service["cap_drop"]
    assert "no-new-privileges:true" in service["security_opt"]
    assert "/tmp" in service["tmpfs"]
    env = service["environment"]
    assert env["PORT"] == "8080"
    assert env["ATTEST_SCENARIO"] == "/app/scenarios/demo-bank-cv-screening"
    assert env["ATTEST_RULES"] == "/app/rules"
    assert env["ATTEST_LEDGER"] == "/app/data/ledger.jsonl"
    assert env["LLM_ENABLED"] == "${LLM_ENABLED:-false}"
    assert env["LLM_API_KEY"] == "${LLM_API_KEY:-}"
    assert env["LLM_USAGE_FILE"] == "/tmp/llm_usage.json"
    assert "healthcheck" in service
    assert "LLM_API_KEY=" not in json.dumps(service["healthcheck"])


def test_workflow_uses_wif_without_long_lived_credentials() -> None:
    text = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    triggers = data[True]
    assert "workflow_dispatch" in triggers
    assert triggers["push"]["branches"] == ["main"]
    assert "deploy/cloudrun/deploy.yml" not in triggers["push"]["paths"]
    assert "deploy/**" in triggers["push"]["paths"]
    assert data["permissions"] == {"contents": "read", "id-token": "write"}
    assert "credentials_json" not in text
    assert "GOOGLE_APPLICATION_CREDENTIALS" not in text
    assert "service_account_keys" not in text
    steps = data["jobs"]["deploy"]["steps"]
    auth = next(step for step in steps if "auth@" in str(step.get("uses", "")))
    assert auth["uses"].startswith("google-github-actions/auth@")
    assert "workload_identity_provider" in auth["with"]
    assert "service_account" in auth["with"]
    assert "private_key" not in json.dumps(auth).lower()
    deploy_step = next(step for step in steps if step.get("name") == "Deploy Cloud Run service")
    run_text = deploy_step["run"]
    for flag in (
        "--min-instances=0",
        "--max-instances=1",
        "--cpu=1",
        "--memory=512Mi",
        "--allow-unauthenticated",
        "--service-account=",
        "LLM_API_KEY=attest-llm-api-key:latest",
        "python3 deploy/cloudrun/smoke.py",
    ):
        assert flag in run_text
    assert "gcloud secrets describe attest-llm-api-key" in run_text
    assert "LLM_ENABLED=true requires" in run_text
    assert "LLM_API_KEY=" not in run_text.split("--set-env-vars", 1)[1]


def test_bootstrap_script_contract() -> None:
    text = (ROOT / "deploy" / "cloudrun" / "bootstrap.sh").read_text(encoding="utf-8")
    for needle in (
        "set -euo pipefail",
        "billingbudgets.googleapis.com",
        "gcloud iam service-accounts create",
        "gcloud artifacts repositories create",
        "roles/logging.logWriter",
        "roles/artifactregistry.reader",
        "roles/run.admin",
        "roles/artifactregistry.writer",
        "roles/iam.serviceAccountUser",
        "roles/iam.workloadIdentityUser",
        "principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}/attribute.repository/${GITHUB_REPO}",
        "attribute.repository=assertion.repository",
        "assertion.ref == '${GITHUB_REF_CONDITION}'",
        "refs/heads/main",
        "--data-file=-",
        "roles/secretmanager.secretAccessor",
        "gcloud billing budgets create",
        "--threshold-rule=percent=0.5",
        "--threshold-rule=percent=0.9",
        "--threshold-rule=percent=1.0",
        "BUDGET_AMOUNT:-5",
        "WARNING: BILLING_ACCOUNT not set",
    ):
        assert needle in text, needle
    assert "gcloud secrets versions access" not in text
    assert 'echo "$LLM_API_KEY"' not in text


def test_deploy_script_contract() -> None:
    text = (ROOT / "deploy" / "cloudrun" / "deploy.sh").read_text(encoding="utf-8")
    for needle in (
        "set -euo pipefail",
        "MAX_INSTANCES:-1",
        "MIN_INSTANCES:-0",
        "CPU:-1",
        "MEMORY:-512Mi",
        "--allow-unauthenticated",
        "--max-instances=",
        "--min-instances=",
        "--cpu=",
        "--memory=",
        "--service-account=",
        "docker build --platform linux/amd64",
        "docker push",
        "--data-file=-",
        "LLM_API_KEY=${SECRET_NAME}:latest",
        "LLM_ENABLED=true requires LLM_API_KEY",
        "smoke.py",
        "LLM_USAGE_FILE=/tmp/llm_usage.json",
    ):
        assert needle in text, needle
    assert 'echo "$LLM_API_KEY"' not in text


def test_shell_scripts_are_executable_and_parse() -> None:
    for name in ("bootstrap.sh", "deploy.sh"):
        path = ROOT / "deploy" / "cloudrun" / name
        assert path.stat().st_mode & 0o111
        result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
    assert (ROOT / "deploy" / "cloudrun" / "smoke.py").stat().st_mode & 0o111
