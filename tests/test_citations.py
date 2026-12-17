from __future__ import annotations

from pathlib import Path

import pytest

from attest.citations import CitationReport, find_citations, split_claims, validate_claims
from attest.evaluate import evaluate
from attest.evidence import Bundle
from attest.models import Pack

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"


@pytest.fixture(scope="module")
def bundle() -> Bundle:
    return Bundle.load(SCENARIO)


@pytest.fixture(scope="module")
def pack(bundle: Bundle) -> Pack:
    return evaluate(bundle, ROOT / "rules", generated_at="2028-01-15T12:00:00Z")


def test_valid_claim_with_evidence_path(pack: Pack, bundle: Bundle) -> None:
    text = (
        "The system records every screening decision automatically [EU-LOG-001](scan/logging.json)."
    )
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == [text]
    assert report.dropped_claims == []
    assert report.cited_rule_ids == ["EU-LOG-001"]
    assert report.hallucinated_rule_ids == []
    assert report.unknown_evidence_paths == []
    assert report.valid_citations == 1
    assert report.uncited_claims == 0
    assert report.render() == text


def test_valid_claim_with_fragment_and_base_path(pack: Pack, bundle: Bundle) -> None:
    fragment_text = "Bias was evaluated per group [EU-DAT-001](scan/evaluation.json#bias)."
    base_text = "Bias was evaluated per group [EU-DAT-001](scan/evaluation.json)."
    assert validate_claims(fragment_text, pack, bundle).kept_claims == [fragment_text]
    assert validate_claims(base_text, pack, bundle).kept_claims == [base_text]


def test_valid_claim_with_attested_document(pack: Pack, bundle: Bundle) -> None:
    text = "A quality management system is documented [EU-QMS-001](docs/qms-manual.md)."
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == [text]
    assert report.unknown_evidence_paths == []


def test_unknown_rule_id_is_dropped_and_reported(pack: Pack, bundle: Bundle) -> None:
    text = "The tool is certified [EU-ZZZ-999]."
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == []
    assert report.hallucinated_rule_ids == ["EU-ZZZ-999"]
    assert report.dropped_claims[0].reasons == ["rule EU-ZZZ-999 is not in the pack"]
    assert report.render() == ""


def test_rule_not_in_pack_is_dropped(pack: Pack, bundle: Bundle) -> None:
    # EU-GPA-001 exists in the vendored rules but is not applicable to this scenario, so it is
    # not a finding in the pack.
    text = "The model provider publishes a training-content summary [EU-GPA-001]."
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == []
    assert report.hallucinated_rule_ids == ["EU-GPA-001"]


def test_evidence_path_belonging_to_another_rule_is_rejected(pack: Pack, bundle: Bundle) -> None:
    text = "Logging is complete [EU-LOG-001](docs/qms-manual.md)."
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == []
    assert report.unknown_evidence_paths == ["docs/qms-manual.md"]
    assert "not valid for EU-LOG-001" in report.dropped_claims[0].reasons[0]


def test_unknown_evidence_path_is_rejected(pack: Pack, bundle: Bundle) -> None:
    text = "Logging is complete [EU-LOG-001](scan/made-up.json)."
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == []
    assert report.unknown_evidence_paths == ["scan/made-up.json"]


def test_uncited_claim_is_dropped(pack: Pack, bundle: Bundle) -> None:
    text = "The system is fully compliant and safe."
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == []
    assert report.uncited_claims == 1
    assert report.dropped_claims[0].reasons == ["uncited claim"]


def test_missing_rule_can_be_cited_but_not_with_evidence_path(pack: Pack, bundle: Bundle) -> None:
    bare = "The fundamental rights impact assessment is missing [EU-FRI-001]."
    with_path = "The fundamental rights impact assessment is missing [EU-FRI-001](docs/fria.md)."
    assert validate_claims(bare, pack, bundle).kept_claims == [bare]
    rejected = validate_claims(with_path, pack, bundle)
    assert rejected.kept_claims == []
    assert rejected.unknown_evidence_paths == ["docs/fria.md"]


def test_mixed_text_keeps_only_clean_sentences(pack: Pack, bundle: Bundle) -> None:
    text = (
        "The system records every decision [EU-LOG-001](scan/logging.json). "
        "It also blocks prohibited practices [EU-PRO-001](docs/prohibited-practices-screening.md). "
        "A magic module guarantees compliance [EU-ZZZ-999]. "
        "A second uncited statement. "
        "It was audited [EU-ROB-001](scan/not-there.json)."
    )
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == [
        "The system records every decision [EU-LOG-001](scan/logging.json).",
        "It also blocks prohibited practices [EU-PRO-001](docs/prohibited-practices-screening.md).",
    ]
    assert report.uncited_claims == 1
    assert report.hallucinated_rule_ids == ["EU-ZZZ-999"]
    assert report.unknown_evidence_paths == ["scan/not-there.json"]
    assert len(report.dropped_claims) == 3
    assert "EU-ZZZ-999" not in report.render()
    assert "not-there.json" not in report.render()


def test_multiple_citations_one_invalid_drops_the_sentence(pack: Pack, bundle: Bundle) -> None:
    text = (
        "Logging and quality management are in place "
        "[EU-LOG-001](scan/logging.json) [EU-QMS-001](docs/qms-manual.md) [EU-ZZZ-999]."
    )
    report = validate_claims(text, pack, bundle)
    assert report.kept_claims == []
    assert report.hallucinated_rule_ids == ["EU-ZZZ-999"]
    assert report.valid_citations == 0


def test_rendered_text_is_clean_on_revalidation(pack: Pack, bundle: Bundle) -> None:
    text = (
        "The system records every decision [EU-LOG-001](scan/logging.json). "
        "A shaky claim cites nothing valid [EU-UNT-404](scan/made-up.json). "
        "Human review is mandatory [EU-OVS-001](scan/oversight.json)."
    )
    first = validate_claims(text, pack, bundle)
    assert len(first.kept_claims) == 2
    second = validate_claims(first.render(), pack, bundle)
    assert second.hallucinated_rule_ids == []
    assert second.unknown_evidence_paths == []
    assert second.dropped_claims == []
    assert second.uncited_claims == 0
    assert second.kept_claims == first.kept_claims
    cited = find_citations(first.render())
    assert cited and all(
        finding_id in {f.rule_id for f in pack.findings}
        for finding_id in (c.rule_id for c in cited)
    )


def test_split_claims_handles_brackets_and_newlines() -> None:
    text = "First sentence [EU-LOG-001](scan/logging.json).\nSecond line without dot [EU-OVS-001]"
    assert split_claims(text) == [
        "First sentence [EU-LOG-001](scan/logging.json).",
        "Second line without dot [EU-OVS-001]",
    ]


def test_report_render_joins_kept_claims() -> None:
    report = CitationReport(kept_claims=["One [EU-LOG-001].", "Two [EU-OVS-001]."])
    assert report.render() == "One [EU-LOG-001]. Two [EU-OVS-001]."
