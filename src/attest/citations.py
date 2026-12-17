"""Citation validation for narrative claims.

A claim is one sentence. Every surviving sentence must carry at least one citation of the
form ``[RULE-ID]`` or ``[RULE-ID](evidence/path)``. A sentence is dropped whole when any
citation names a rule that is not in the pack or an evidence path that does not belong to
the cited finding (or does not exist in the scenario bundle).
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from .evidence import Bundle
from .models import Finding, Pack

CITATION_RE = re.compile(r"\[([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\](?:\(([^()\s]+)\))?")
SENTENCE_END = ".!?"


class Citation(BaseModel):
    rule_id: str
    evidence_path: str | None = None
    raw: str


class DroppedClaim(BaseModel):
    text: str
    reasons: list[str] = Field(default_factory=list)


class CitationReport(BaseModel):
    kept_claims: list[str] = Field(default_factory=list)
    dropped_claims: list[DroppedClaim] = Field(default_factory=list)
    cited_rule_ids: list[str] = Field(default_factory=list)
    hallucinated_rule_ids: list[str] = Field(default_factory=list)
    unknown_evidence_paths: list[str] = Field(default_factory=list)
    valid_citations: int = 0
    uncited_claims: int = 0

    def render(self) -> str:
        """Return only the claims that passed validation."""
        return " ".join(self.kept_claims)


def split_claims(text: str) -> list[str]:
    """Split text into sentence-level claims without breaking citations or paths."""
    claims: list[str] = []
    buffer: list[str] = []
    depth = 0
    for index, char in enumerate(text):
        if char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        if char == "\n" and depth == 0:
            sentence = "".join(buffer).strip()
            if sentence:
                claims.append(sentence)
            buffer = []
            continue
        buffer.append(char)
        if (
            depth == 0
            and char in SENTENCE_END
            and (index + 1 == len(text) or text[index + 1].isspace())
        ):
            sentence = "".join(buffer).strip()
            if sentence:
                claims.append(sentence)
            buffer = []
    tail = "".join(buffer).strip()
    if tail:
        claims.append(tail)
    return claims


def find_citations(text: str) -> list[Citation]:
    return [
        Citation(rule_id=match.group(1), evidence_path=match.group(2), raw=match.group(0))
        for match in CITATION_RE.finditer(text)
    ]


def _base(path: str) -> str:
    return path.split("#", 1)[0]


def _allowed_evidence(finding: Finding) -> tuple[set[str], set[str]]:
    full: set[str] = set()
    bases: set[str] = set()
    for criterion in finding.criteria:
        for evidence in criterion.evidence:
            full.add(evidence)
            bases.add(_base(evidence))
    for attestation in finding.attestations:
        full.add(attestation.path)
        bases.add(_base(attestation.path))
    return full, bases


def _path_valid(path: str, full: set[str], bases: set[str]) -> bool:
    if path in full:
        return True
    return "#" not in path and path in bases


def validate_claims(text: str, pack: Pack, bundle: Bundle) -> CitationReport:
    """Keep only sentences whose citations all resolve to valid rules and evidence."""
    findings = {finding.rule_id: finding for finding in pack.findings}
    allowed = {rule_id: _allowed_evidence(finding) for rule_id, finding in findings.items()}
    report = CitationReport()

    for claim in split_claims(text):
        citations = find_citations(claim)
        if not citations:
            report.uncited_claims += 1
            report.dropped_claims.append(DroppedClaim(text=claim, reasons=["uncited claim"]))
            continue

        reasons: list[str] = []
        invalid_rule_ids: list[str] = []
        invalid_paths: list[str] = []
        for citation in citations:
            finding = findings.get(citation.rule_id)
            if finding is None:
                reasons.append(f"rule {citation.rule_id} is not in the pack")
                invalid_rule_ids.append(citation.rule_id)
                continue
            if citation.evidence_path:
                full, bases = allowed[citation.rule_id]
                valid = _path_valid(citation.evidence_path, full, bases)
                if valid and not (bundle.root / _base(citation.evidence_path)).is_file():
                    valid = False
                if not valid:
                    reasons.append(
                        f"evidence {citation.evidence_path} is not valid for {citation.rule_id}"
                    )
                    invalid_paths.append(citation.evidence_path)

        if reasons:
            report.dropped_claims.append(DroppedClaim(text=claim, reasons=reasons))
            for rule_id in invalid_rule_ids:
                if rule_id not in report.hallucinated_rule_ids:
                    report.hallucinated_rule_ids.append(rule_id)
            for path in invalid_paths:
                if path not in report.unknown_evidence_paths:
                    report.unknown_evidence_paths.append(path)
            continue

        report.kept_claims.append(claim)
        report.valid_citations += len(citations)
        for citation in citations:
            if citation.rule_id not in report.cited_rule_ids:
                report.cited_rule_ids.append(citation.rule_id)

    return report
