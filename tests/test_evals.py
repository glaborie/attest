from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest

from attest.citations import split_claims
from attest.evals import (
    REQUIRED_METRICS,
    build_report,
    check_gate,
    evaluate_abstention,
    evaluate_citations,
    evaluate_verdicts,
    load_golden,
    load_mutations,
    main,
)
from attest.evaluate import evaluate
from attest.evidence import Bundle as BundleCls
from attest.models import Pack
from attest.narrator import StubNarrator

ROOT = Path(__file__).resolve().parent.parent
SCENARIO = ROOT / "scenarios" / "demo-bank-cv-screening"
GOLDEN_PATH = ROOT / "evaluation" / "golden.json"
MUTATIONS_PATH = ROOT / "golden" / "mutations.yaml"


@pytest.fixture(scope="module")
def bundle() -> BundleCls:
    return BundleCls.load(SCENARIO)


@pytest.fixture(scope="module")
def pack(bundle: BundleCls) -> Pack:
    return evaluate(bundle, ROOT / "rules", generated_at="2028-01-15T12:00:00Z")


@pytest.fixture(scope="module")
def golden() -> dict:
    return load_golden(GOLDEN_PATH)


@pytest.fixture(scope="module")
def mutations() -> list[dict]:
    return load_mutations(MUTATIONS_PATH)


def test_golden_fixture_matches_current_engine(pack: Pack, golden: dict) -> None:
    actual = {finding.rule_id: finding.status.value for finding in pack.findings}
    assert golden["base_expected_statuses"] == actual
    assert golden["thresholds"] == {
        "verdict_accuracy_min": 1.0,
        "retrieval_recall_at_5_min": 0.95,
        "hallucinated_citations_max": 0,
    }


def test_verdict_accuracy_on_base_and_all_mutations(golden: dict, mutations: list[dict]) -> None:
    verdicts = evaluate_verdicts(
        SCENARIO, ROOT / "rules", golden["base_expected_statuses"], mutations
    )
    assert verdicts["cases"] == 56
    assert verdicts["correct"] == 56
    assert verdicts["accuracy"] == 1.0
    assert verdicts["misses"] == []


def test_verdict_accuracy_counts_base_and_mutation_misses(
    golden: dict, mutations: list[dict]
) -> None:
    wrong_base = copy.deepcopy(golden["base_expected_statuses"])
    wrong_base["EU-LOG-001"] = "gap"
    wrong_mutations = copy.deepcopy(mutations)
    wrong_mutations[0]["expect"] = "missing"
    verdicts = evaluate_verdicts(SCENARIO, ROOT / "rules", wrong_base, wrong_mutations)
    assert verdicts["cases"] == 56
    assert verdicts["correct"] == 54
    assert verdicts["accuracy"] == pytest.approx(54 / 56)
    scopes = [miss["scope"] for miss in verdicts["misses"]]
    assert "base" in scopes
    assert any(scope.startswith("mutation:") for scope in scopes)
    assert {miss["rule_id"] for miss in verdicts["misses"]} == {"EU-LOG-001"}


def test_verdict_accuracy_unknown_base_rule_is_a_miss(golden: dict, mutations: list[dict]) -> None:
    base = copy.deepcopy(golden["base_expected_statuses"])
    base["EU-XXX-999"] = "proven_by_scan"
    verdicts = evaluate_verdicts(SCENARIO, ROOT / "rules", base, mutations)
    assert verdicts["cases"] == 57
    assert verdicts["correct"] == 56
    assert verdicts["misses"][0]["actual"] is None


def test_citation_metrics_clean_stub_narrative(pack: Pack, bundle: BundleCls) -> None:
    result = StubNarrator().generate(pack, bundle)
    metrics = evaluate_citations(result.text, pack, bundle)
    assert metrics["citation_count"] == 39
    assert metrics["valid_citations"] == 39
    assert metrics["citation_precision"] == 1.0
    assert metrics["hallucinated_citations"] == 0
    assert metrics["dropped_claims"] == 0


def test_citation_metrics_detect_hallucinations_and_uncited_claims(
    pack: Pack, bundle: BundleCls
) -> None:
    narrative = (
        "Logging is in place [EU-LOG-001](scan/logging.json). "
        "Invented rule [EU-ZZZ-999]. "
        "Wrong path [EU-LOG-001](docs/qms-manual.md). "
        "A statement with no citation."
    )
    metrics = evaluate_citations(narrative, pack, bundle)
    assert metrics["citation_count"] == 3
    assert metrics["valid_citations"] == 1
    assert metrics["citation_precision"] == pytest.approx(1 / 3)
    assert metrics["hallucinated_citations"] == 2
    assert metrics["uncited_claims"] == 1
    assert metrics["dropped_claims"] == 3


def test_abstention_accuracy_on_stub_narrative(pack: Pack, bundle: BundleCls) -> None:
    result = StubNarrator().generate(pack, bundle)
    metrics = evaluate_abstention(result.text, pack)
    assert metrics["cases"] == 7
    assert metrics["correct"] == 7
    assert metrics["accuracy"] == 1.0
    assert metrics["misses"] == []


def test_abstention_flags_missing_rule_without_missing_wording(
    pack: Pack, bundle: BundleCls
) -> None:
    narrative = StubNarrator().generate(pack, bundle).text
    claims = split_claims(narrative)
    stripped = " ".join(claim for claim in claims if "EU-FRI-001" not in claim)
    metrics = evaluate_abstention(stripped, pack)
    assert metrics["cases"] == 7
    assert metrics["accuracy"] == pytest.approx(6 / 7)
    assert metrics["misses"] == ["EU-FRI-001"]


def test_abstention_flags_evidence_path_on_missing_rule(pack: Pack, bundle: BundleCls) -> None:
    base = StubNarrator().generate(pack, bundle).text
    claims = split_claims(base)
    with_path = " ".join(
        "The fundamental rights impact assessment is verified [EU-FRI-001](docs/fria.md)."
        if "EU-FRI-001" in claim
        else claim
        for claim in claims
    )
    metrics = evaluate_abstention(with_path, pack)
    assert metrics["cases"] == 7
    assert metrics["accuracy"] == pytest.approx(6 / 7)
    assert metrics["misses"] == ["EU-FRI-001"]
    without_wording = " ".join(
        "The fundamental rights impact assessment has completed checks [EU-FRI-001]."
        if "EU-FRI-001" in claim
        else claim
        for claim in claims
    )
    metrics2 = evaluate_abstention(without_wording, pack)
    assert metrics2["misses"] == ["EU-FRI-001"]
    assert metrics2["accuracy"] == pytest.approx(6 / 7)


def test_build_report_gate_and_metric_keys() -> None:
    report = build_report(runs=1)
    assert report["schema_version"] == "0.1"
    assert report["pack_id"] == "attest-demo-bank-cv-screening-9007cb43"
    assert report["content_digest"] == (
        "9007cb43201f37c278044ac6daa914473e61246939526674fbbe266a938bfbbc"
    )
    metrics = report["metrics"]
    for key in REQUIRED_METRICS:
        assert key in metrics
    assert metrics["verdict_accuracy"] == 1.0
    assert metrics["verdict_cases"] == 56
    assert metrics["retrieval_recall_at_5"] == 0.975
    assert metrics["retrieval_cases"] == 80
    assert metrics["citation_precision"] == 1.0
    assert metrics["citation_count"] == 39
    assert metrics["hallucinated_citations"] == 0
    assert metrics["abstention_accuracy"] == 1.0
    assert metrics["abstention_cases"] == 7
    assert metrics["p50_latency_ms"] > 0
    assert metrics["cost_usd_per_pack"] == 0.0
    assert metrics["narrative_tokens"] == 0
    assert report["gate"] == {"passed": True, "failures": []}
    assert report["details"]["verdict_misses"] == []
    assert report["details"]["retrieval_misses"] == ["Q-066", "Q-076"]
    assert report["details"]["abstention_misses"] == []


def test_build_report_is_deterministic_except_latency() -> None:
    first = build_report(runs=1)
    second = build_report(runs=1)
    first_metrics = dict(first["metrics"])
    second_metrics = dict(second["metrics"])
    first_metrics.pop("p50_latency_ms")
    second_metrics.pop("p50_latency_ms")
    assert first_metrics == second_metrics
    assert first["details"] == second["details"]
    assert first["gate"] == second["gate"]


def test_check_gate_reports_each_failure(golden: dict) -> None:
    thresholds = golden["thresholds"]
    metrics = {
        "verdict_accuracy": 0.99,
        "retrieval_recall_at_5": 0.94,
        "citation_precision": 1.0,
        "hallucinated_citations": 2,
        "abstention_accuracy": 1.0,
        "p50_latency_ms": 1.0,
        "cost_usd_per_pack": 0.0,
    }
    failures = check_gate(metrics, thresholds)
    assert len(failures) == 3
    assert any("hallucinated_citations" in item for item in failures)
    assert any("verdict_accuracy" in item for item in failures)
    assert any("retrieval_recall_at_5" in item for item in failures)
    assert check_gate({}, thresholds)[0].startswith("missing metric")
    passing = dict(metrics)
    passing.update(verdict_accuracy=1.0, retrieval_recall_at_5=0.95, hallucinated_citations=0)
    assert check_gate(passing, thresholds) == []


def test_cli_writes_report_and_fails_a_broken_gate(tmp_path: Path, golden: dict) -> None:
    out = tmp_path / "report.json"
    assert main(["--out", str(out), "--runs", "1"]) == 0
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["gate"]["passed"] is True
    assert saved["metrics"]["verdict_accuracy"] == 1.0
    assert main(["--check", "--runs", "1"]) == 0

    broken = copy.deepcopy(golden)
    broken["thresholds"]["retrieval_recall_at_5_min"] = 0.99
    golden_path = tmp_path / "golden.json"
    golden_path.write_text(json.dumps(broken), encoding="utf-8")
    assert main(["--check", "--runs", "1", "--golden", str(golden_path)]) == 1


def test_mutation_applier_is_covered_by_golden_mutations(
    tmp_path: Path, mutations: list[dict]
) -> None:
    operations = {
        "set": sum(1 for m in mutations if "set" in m),
        "append": sum(1 for m in mutations if "append" in m),
        "delete": sum(1 for m in mutations if "delete" in m),
    }
    assert operations == {"set": 13, "append": 1, "delete": 3}
    dest = tmp_path / "scenario"
    shutil.copytree(SCENARIO, dest)
    with pytest.raises(ValueError):
        from attest.evals import apply_mutation

        apply_mutation(dest, {"name": "bad", "unknown": True})
