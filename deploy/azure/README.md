# Optional: Azure Container Apps Bicep parity (emulator-validated only)

**Status: emulator-validated only (not deployed to Azure).** There is no real Azure subscription
attached to this work, so nothing here is a claim of an Azure deployment or a live Azure URL. The
decision and its limits are recorded in [ADR 0007](../../docs/adr/0007-azure-container-apps-emulator-parity.md).

This optional path describes the same read-only demo image with Azure Container Apps Bicep. It is
independent of the GCP Cloud Run deployment and does not block the release, CI or the demo.

## Files

- `main.bicep`: a Container Apps managed environment and a Container App for `attest-demo:local`.
  It keeps the minimum at 0 and maximum at 1 replica, 1 CPU / 512 MiB, external ingress on port
  8080, `/health` readiness and liveness probes, the same env contract as Compose and Cloud Run,
  and an optional `@secure()` `llmApiKey` parameter (empty by default). No secret values live in
  the repository, and `LLM_ENABLED` defaults to `false` for the deterministic stub.
- `main.parameters.json`: non-secret parameter file (`westeurope`, `attest-demo`, local image,
  stub mode). It never contains an API key.
- `validate.sh`: the emulator validation script. It refuses to run unless `floci az` is running
  at a localhost endpoint and `az` points at the `floci-az` cloud, compiles the Bicep, deploys
  it to a temporary resource group through the ARM deployment API, asserts the resulting ARM
  state with Python, then removes the resources it created.

## Validate against floci-az

Prerequisites: Docker, `floci`, `az` and the Bicep CLI (`az bicep install` once if missing).

```bash
floci az start
bash deploy/azure/validate.sh
```

The script runs `floci az setup` in its own isolated config, builds `main.bicep`, creates a fresh
`attest-az-validate-<pid>` resource group, deploys `main.parameters.json`, verifies the Container
App ARM shape (image, env contract, empty secrets, resources, scale, ingress, probes, outputs and
no echoed secure parameter), and cleans up. Set `KEEP_RESOURCES=1` to inspect the resources; the
script still creates only a fresh group and refuses an existing group name.

To pass a hosted inference key at deploy time, never write it to a file: use the secure parameter
`llmApiKey` with the Bicep/ARM deployment and set `llmEnabled` to `true` in your own parameters
file outside the repository, or leave both unset for the zero-cost deterministic stub.

## What this validation proves, and what it cannot

Floci-az validated the ARM API shape and Bicep template evaluation: the managed environment, the
Container App resource, its image/env/resource/scale/ingress/probe configuration, the optional
secure parameter plumbing and the deployment outputs. The default emulator mode for Container
Apps keeps ARM and revision state without starting containers.

It does not prove, and this repository does not claim:

- **RBAC enforcement**: floci-az stores role assignments but does not enforce them.
- **Entra validation**: the emulator disables Entra token validation and does not verify the
  client secret.
- **Ingress and TLS**: the emulator returns an `azurecontainerapps.io` FQDN shape but provisions
  no real DNS, managed certificate, TLS termination, custom domain, WAF or traffic routing.
- **Real container execution**: in the default mocked mode no image is pulled, no container
  starts, `/health` probes are not executed, revisions do not become live, and logs, scaling,
  monitoring and quotas are not real.
- **Azure billing, policy, region capacity and production support**: none of these exist in the
  emulator.

If a real Azure subscription is added later, ADR 0003's conditional flip can be revisited and
this ADR superseded after a human-reviewed deployment decision.
