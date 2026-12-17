# ADR 0001: Vendor the obligation packs and use one fictional client scenario

Status: accepted (2026-12-17)

## Context

Attest needs authoritative obligation data for the Swiss market and must be defensible without
legal review of every line. The same author maintains `ai-compliance-pentest`, which already holds
EU AI Act (as amended by Digital Omnibus, Reg. 2026/1744) and FINMA packs, validated and dated
2026-11-21. A real client's evidence cannot be published while job searching.

## Decision

- Vendor `rules/eu/eu-ai-act.json`, `rules/ch/finma.json` and `rules/schema/` unchanged from
  `ai-compliance-pentest` commit 816b1e489 (MIT), recorded in `rules/PROVENANCE.md`. Fixes go to the
  source repo, not here.
- The first and reference scenario is the fictional Alpenrose Bank AG (fictional) CV-Screen system,
  classified high-risk under Annex III 4(a), with the assessment date 2028-01-15 so all current
  high-risk obligations are in force. The fiction is marked in every document and in the pack.
- The pack carries a disclaimer: technical evidence, not a conformity assessment, not legal advice.

## Consequences

- Rule changes arrive by bumping the pinned commit, not by editing JSON here.
- The scenario is fully publishable and doubles as a reproducible demonstration and test fixture.
- Reviewers may recognise the pack format from `ai-compliance-pentest`; the new value is the status
  derivation, hash-verified attestations, ledger and published measurement.
