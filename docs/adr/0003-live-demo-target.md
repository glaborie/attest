# ADR 0003: Live demo target is Cloud Run; Azure is at most an emulator-validated parity artifact

Status: superseded by ADR 0005 (2026-12-18)

## Context

The local Azure CLI has no real subscription attached; `az account list` shows only the local
`floci-az` emulator (subscription 00000000-...-0001). The Azure project notes in `~/projects/azure`
record that the free trial was already used and that floci stores RBAC assignments without enforcing
them, disables Entra token validation, and mocks container services. A live demo cannot honestly be
"deployed on Azure" from this host, and weeks 1 and 2 spend nothing.

The project's purpose is a public, clickable artefact, not an Azure certification.

Superseded by [ADR 0005](0005-gcp-cloud-run-and-local-docker.md) on 2026-12-18. The conditional flip to Azure was not taken; the Cloud Run, local Docker Compose and optional Kubernetes decisions are recorded there.

## Decision

- Week 3 deploy target: GCP Cloud Run, read-only demo, no secrets in the container image, hard
  monthly budget cap, scale-to-zero. Existing GCP experience makes this the shortest reliable path.
- Azure Container Apps Bicep is optional, timeboxed, and if built must be labelled
  "validated against floci-az only" with the emulator limits stated. No claim of an Azure deployment.
- If Guillaume opens a real Azure pay-as-you-go subscription before week 3 and wants it, the decision
  flips to Container Apps and this ADR is superseded.

## Consequences

- The demo can be public by design day.
- The Azure gap noted in the ZKB spec is not closed by this project; that remains a separate study item.
- The published write-up must describe exactly where the demo runs and what was not tested.
