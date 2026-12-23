from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AZURE = ROOT / "deploy" / "azure"
BICEP = AZURE / "main.bicep"
PARAMETERS = AZURE / "main.parameters.json"
SCRIPT = AZURE / "validate.sh"
README = AZURE / "README.md"
ADR = ROOT / "docs" / "adr" / "0007-azure-container-apps-emulator-parity.md"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_bicep_and_parameters_define_emulator_only_container_app() -> None:
    bicep = _text(BICEP)
    assert "emulator-validated only" in bicep.lower()
    for needle in (
        "Microsoft.App/managedEnvironments@2024-03-01",
        "Microsoft.App/containerApps@2024-03-01",
        "@secure()",
        "param llmApiKey string = ''",
        "param llmEnabled bool = false",
        "minReplicas: 0",
        "maxReplicas: 1",
        "cpu: json('1.0')",
        "memory: '512Mi'",
        "external: true",
        "targetPort: 8080",
        "path: '/health'",
        "ATTEST_SCENARIO",
        "/app/scenarios/demo-bank-cv-screening",
        "ATTEST_RULES",
        "/app/rules",
        "ATTEST_LEDGER",
        "/app/data/ledger.jsonl",
        "LLM_ENABLED",
        "LLM_MAX_TOKENS_PER_RUN",
        "LLM_MAX_TOKENS_PER_DAY",
    ):
        assert needle in bicep, needle
    assert "secrets: appSecrets" in bicep
    assert "secretRef: 'llm-api-key'" in bicep

    params = json.loads(_text(PARAMETERS))["parameters"]
    assert params["location"]["value"] == "westeurope"
    assert params["namePrefix"]["value"] == "attest-demo"
    assert params["image"]["value"] == "attest-demo:local"
    assert params["llmEnabled"]["value"] is False
    assert "llmApiKey" not in params
    assert "secret" not in _text(PARAMETERS).lower()


def test_validation_script_is_executable_and_guards_the_emulator() -> None:
    assert SCRIPT.stat().st_mode & 0o111
    result = subprocess.run(
        ["bash", "-n", str(SCRIPT)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    script = _text(SCRIPT)
    for needle in (
        "emulator-validated only",
        "refusing: floci az is not running",
        "not localhost; emulator-validated only",
        'if [[ "$cloud_name" != "floci-az" ]]',
        "az bicep build",
        "az deployment group create",
        "az containerapp show",
        "az containerapp delete",
        "az containerapp env delete",
        "az group delete",
        "trap cleanup EXIT",
        "llmApiKey must stay a secure parameter",
        "no secret values expected without llmApiKey",
    ):
        assert needle in script, needle
    assert "az account set" not in script


def _run_with_stub(
    tmp_path: Path, floci_body: str | None, *, include_floci: bool = True
) -> tuple[subprocess.CompletedProcess[str], Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)
    for name in ("dirname", "python3"):
        target = shutil.which(name)
        assert target is not None
        os.symlink(target, bin_dir / name)
    marker = tmp_path / "az-called"
    az = bin_dir / "az"
    az.write_text(
        f'#!/bin/sh\necho called >> "{marker}"\nexit 99\n',
        encoding="utf-8",
    )
    az.chmod(0o755)
    if include_floci:
        assert floci_body is not None
        floci = bin_dir / "floci"
        floci.write_text(f"#!/bin/sh\n{floci_body}\n", encoding="utf-8")
        floci.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = str(bin_dir)
    result = subprocess.run(
        [shutil.which("bash") or "/bin/bash", str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    return result, marker


def test_validation_refuses_missing_floci_before_touching_any_resource(tmp_path: Path) -> None:
    result, marker = _run_with_stub(tmp_path, None, include_floci=False)
    assert result.returncode != 0
    assert "missing floci" in result.stderr
    assert not marker.exists()


def test_validation_refuses_stopped_or_remote_emulator_before_az_calls(tmp_path: Path) -> None:
    stopped = _run_with_stub(
        tmp_path / "stopped",
        'printf \'%s\\n\' \'{"state":"exited","endpoint":"http://localhost:4577"}\'',
    )
    assert stopped[0].returncode != 0
    assert "refusing: floci az state is 'exited', not running" in stopped[0].stderr
    assert not stopped[1].exists()

    remote = _run_with_stub(
        tmp_path / "remote",
        'printf \'%s\\n\' \'{"state":"running","endpoint":"https://management.azure.com"}\'',
    )
    assert remote[0].returncode != 0
    assert "not localhost; emulator-validated only" in remote[0].stderr
    assert not remote[1].exists()


def test_docs_and_adr_label_emulator_only_and_state_limits() -> None:
    readme = _text(README)
    readme_lower = readme.lower()
    assert "emulator-validated only" in readme_lower
    assert "not deployed to azure" in readme_lower
    assert "floci az start" in readme
    assert "bash deploy/azure/validate.sh" in readme
    for phrase in (
        "rbac enforcement",
        "entra validation",
        "ingress and tls",
        "real container execution",
        "live azure url",
    ):
        assert phrase in readme_lower, phrase

    deploy_doc = _text(ROOT / "docs" / "deploy.md")
    assert "Optional Azure Container Apps parity (emulator-validated only)" in deploy_doc
    assert "deploy/azure/README.md" in deploy_doc
    assert "deploy/azure/" in deploy_doc
    assert "not deployed to" in deploy_doc.lower()
    assert "adr/0007-azure-container-apps-emulator-parity.md" in deploy_doc

    adr = _text(ADR)
    adr_lower = " ".join(adr.lower().split())
    assert "emulator-validated only" in adr_lower
    assert "not deployed to azure" in adr_lower
    assert "does not supersede adr 0005" in adr_lower
    for phrase in (
        "rbac enforcement",
        "entra validation",
        "ingress/tls",
        "no real azure subscription",
    ):
        assert phrase in adr_lower, phrase
