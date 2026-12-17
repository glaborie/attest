from __future__ import annotations

from pathlib import Path

import pytest

from attest.checkers import CHECKERS
from attest.evaluate import evaluate
from attest.evidence import Bundle
from attest.models import Pack, Status
from attest.pack import render_markdown

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"
FIXED_TIME = "2028-01-15T12:00:00Z"

EXPECTED_MISSING = {
    "EU-CON-001",
    "EU-FRI-001",
    "EU-REG-001",
    "CH-FIN-006",
    "CH-FIN-007",
    "CH-FIN-012",
    "CH-FIN-015",
}
EXPECTED_NOT_APPLICABLE = {"EU-VAL-001", "EU-T50-002", "EU-T50-003", "EU-PEN-001"}


@pytest.fixture(scope="module")
def pack() -> Pack:
    return evaluate(Bundle.load(SCENARIO), ROOT / "rules", generated_at=FIXED_TIME)


def by_id(pack: Pack) -> dict[str, object]:
    return {f.rule_id: f for f in pack.findings}


def test_summary_counts(pack: Pack) -> None:
    assert pack.summary == {
        "proven_by_scan": 10,
        "attested_by_document": 18,
        "gap": 0,
        "missing": 7,
        "not_applicable": 4,
    }
    assert len(pack.findings) == 39


def test_missing_and_not_applicable_sets(pack: Pack) -> None:
    findings = by_id(pack)
    assert {
        fid
        for fid, f in findings.items()
        if f.status == Status.MISSING  # type: ignore[attr-defined]
    } == EXPECTED_MISSING
    assert {
        fid
        for fid, f in findings.items()
        if f.status == Status.NOT_APPLICABLE  # type: ignore[attr-defined]
    } == EXPECTED_NOT_APPLICABLE


def test_every_checker_rule_passes_on_the_base_scenario(pack: Pack) -> None:
    findings = by_id(pack)
    for rule_id in CHECKERS:
        finding = findings[rule_id]
        assert finding.status == Status.PROVEN_BY_SCAN, (  # type: ignore[attr-defined]
            rule_id,
            finding.status,  # type: ignore[attr-defined]
            finding.reason,  # type: ignore[attr-defined]
        )


def test_findings_carry_citations_and_evidence(pack: Pack) -> None:
    for f in pack.findings:
        assert f.provision
        assert f.source
        assert f.requirement
        if f.status in {Status.PROVEN_BY_SCAN, Status.ATTESTED_BY_DOCUMENT}:
            assert f.criteria or f.attestations


def test_content_digest_is_stable_and_ignores_generated_at() -> None:
    first = evaluate(Bundle.load(SCENARIO), ROOT / "rules", generated_at=FIXED_TIME)
    second = evaluate(Bundle.load(SCENARIO), ROOT / "rules", generated_at="2030-01-01T00:00:00Z")
    assert first.content_digest == second.content_digest
    assert first.pack_id == second.pack_id
    assert first.generated_at != second.generated_at


def test_markdown_renders(pack: Pack) -> None:
    markdown = render_markdown(pack)
    assert pack.content_digest in markdown
    assert "EU-CON-001" in markdown
    assert "proven_by_scan" in markdown
    assert "Alpenrose Bank AG (fictional)" in markdown
