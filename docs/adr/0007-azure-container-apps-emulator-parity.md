# ADR 0007: Azure Container Apps Bicep is emulator-validated only

Status: accepted (2026-12-23). **Emulator-validated only; not deployed to Azure.** Does not
supersede ADR 0005 or change the Cloud Run target.

## Context

Issue #11 keeps Azure Container Apps Bicep as optional parity work. ADR 0003 left a conditional
flip to Azure open, ADR 0005 closed that condition for the public demo, and there is still no
real Azure subscription on this host. The local `floci-az` emulator serves the
`Microsoft.App` ARM surface, but it stores RBAC assignments without enforcing them, disables
Entra token validation and mocks container services by default. An Azure Bicep artifact cannot
be advertised as an Azure deployment from this environment.

## Decision

- Add `deploy/azure/main.bicep`, `main.parameters.json`, `validate.sh` and `README.md` as an
  optional parity artifact for the same demo image, labelled emulator-validated only everywhere.
- The Bicep describes a Container Apps managed environment and Container App with the same env
  contract as Compose and Cloud Run, min 0 / max 1 replicas, 1 CPU / 512 MiB, external ingress
  on port 8080, `/health` readiness and liveness probes, `LLM_ENABLED=false` by default and an
  optional `@secure()` `llmApiKey` parameter with no value in the repository.
- `validate.sh` requires a running local `floci-az` endpoint and the `floci-az` az cloud, compiles
  and deploys the Bicep into a fresh temporary resource group, asserts the ARM resource shape and
  outputs, and removes the resources it created. It refuses missing, remote or non-floci clouds.
- This ADR records the decision for the optional parity path. ADR 0003 is not updated or
  superseded because no real Azure subscription is used.

## Consequences

- The repository has a reproducible comparison artifact without an Azure bill or a false claim
  of Azure deployment.
- Floci-az proves ARM API shape and Bicep evaluation only. It cannot prove RBAC enforcement,
  Entra validation, ingress/TLS, real image pull, container startup, probes, logs, scaling,
  quotas, policy or billing; those limits are documented in `deploy/azure/README.md`.
- If a real Azure subscription is added, a later human-reviewed change can revisit ADR 0003 and
  supersede this ADR. The Cloud Run path, release v0.1.0, CI and the offline evaluation are
  unaffected.
