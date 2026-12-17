from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Status(StrEnum):
    PROVEN_BY_SCAN = "proven_by_scan"
    ATTESTED_BY_DOCUMENT = "attested_by_document"
    GAP = "gap"
    MISSING = "missing"
    NOT_APPLICABLE = "not_applicable"


class CriterionResult(BaseModel):
    criterion: str
    passed: bool
    detail: str
    evidence: list[str] = Field(default_factory=list)


class Attestation(BaseModel):
    path: str
    kind: str
    attested_by: str
    role: str
    date: str
    sha256: str


class DocumentCheck(BaseModel):
    path: str
    attested: bool
    reason: str


class Finding(BaseModel):
    rule_id: str
    ruleset: str
    title: str
    provision: str
    instrument: str = ""
    requirement: str
    severity: str
    effective_date: str
    automatable: str
    status: Status
    reason: str
    criteria: list[CriterionResult] = Field(default_factory=list)
    attestations: list[Attestation] = Field(default_factory=list)
    remediation: str | None = None
    source: str = ""
    notes: str | None = None


class Pack(BaseModel):
    schema_version: str = "0.1"
    pack_id: str
    scenario: str
    client: str
    system_name: str
    as_of: str
    generated_at: str
    roles: list[str]
    classes: list[str]
    rulesets: list[str]
    content_digest: str
    summary: dict[str, int]
    findings: list[Finding]
    ledger: dict[str, Any] | None = None
    disclaimer: str = (
        "Technical evidence generated for a fictional demo client. Not a conformity assessment and "
        "not legal advice."
    )
