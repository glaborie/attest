# ADR 0002: Five evidence statuses, hash-verified documents, chained ledger

Status: accepted (2026-12-17)

## Context

An obligation cannot honestly be reduced to "compliant" or "not compliant". A scanner can prove
certain technical controls, a document can attest organisational facts only if its integrity and
signer are recorded, and some obligations are out of scope for a given system. The distinction
between what a scanner proves and what only a document can attest is the core idea carried over
from `ai-compliance-pentest`.

## Decision

Each applicable obligation gets exactly one status:

- `proven_by_scan`: every machine-checkable criterion passed, and any required document for a
  `partial` or `conditional` obligation is attested.
- `attested_by_document`: no checker exists (or the rule is `none`), and all mapped documents exist,
  match the sha256 recorded in `evidence-manifest.yaml`, and name a signer.
- `gap`: at least one machine-checkable criterion failed. Remediation lists the failing criteria.
- `missing`: evidence the obligation needs is absent, deleted, tampered with, or not mapped.
- `not_applicable`: excluded in `scope.yaml` with a written reason (for example context-only rules).

`partial` and `conditional` rules are only `proven_by_scan` when both the machine criteria pass and
the required attestation documents verify. A pass from a checker never upgrades a `none` rule.

Every evaluation appends a JSONL ledger entry containing the pack id, scenario, as of date, summary
and content digest, chained with sha256 over the previous entry hash and the canonical payload. The
content digest excludes timestamps and ledger fields so the same inputs reproduce it.

## Consequences

- A pack states the limits of its own certainty, which is the point.
- Editing a signed document or a pack is detectable; the CLI verifier returns a non-zero exit.
- Statuses are derived from data; tests assert the exact status for the base scenario and each
  single-control mutation.
