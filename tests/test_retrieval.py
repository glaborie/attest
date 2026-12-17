from __future__ import annotations

import json
from pathlib import Path

import pytest

from attest.retrieval import RuleRetriever, build_match_query, evaluate_retrieval

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "golden" / "obligation_questions.jsonl"


@pytest.fixture(scope="module")
def retriever() -> RuleRetriever:
    instance = RuleRetriever(ROOT / "rules")
    yield instance
    instance.close()


def load_questions() -> list[dict]:
    return [
        json.loads(line)
        for line in QUESTIONS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_index_contains_all_rules(retriever: RuleRetriever) -> None:
    assert retriever.rule_count == 41
    assert retriever.ruleset_of("EU-LOG-001") == "EU-AI-ACT-2026"
    assert retriever.ruleset_of("CH-FIN-016") == "CH-FINMA-2026"


def test_empty_and_stopword_queries_return_no_hits(retriever: RuleRetriever) -> None:
    assert retriever.search("") == []
    assert retriever.search("what is the of and", k=5) == []
    assert len(retriever.search("logging", k=0)) == 0


def test_golden_questions_meet_recall_target(retriever: RuleRetriever) -> None:
    metrics = evaluate_retrieval(retriever, load_questions(), k=5)
    assert metrics["n"] == 80
    assert metrics["recall_at_k"] >= 0.95, metrics
    assert len(metrics["misses"]) <= 4, metrics["misses"]


def test_golden_questions_meet_quality_floors(retriever: RuleRetriever) -> None:
    metrics = evaluate_retrieval(retriever, load_questions(), k=5)
    assert metrics["top1_accuracy"] >= 0.60, metrics
    assert metrics["mrr"] >= 0.70, metrics


def test_known_query_returns_expected_rule_first(retriever: RuleRetriever) -> None:
    hits = retriever.search(
        "How long must automatic event logs of a high-risk AI system be retained?", k=5
    )
    assert hits
    assert hits[0].rule_id == "EU-LOG-001"
    assert hits[0].provision == "Art. 12 and Art. 19"
    assert hits[0].score >= hits[1].score


def test_attested_document_query_finds_its_rule(retriever: RuleRetriever) -> None:
    hits = retriever.search("instructions for use limitations accuracy human oversight", k=5)
    assert any(hit.rule_id == "EU-TRP-001" for hit in hits)


def test_quotes_and_punctuation_do_not_break_query(retriever: RuleRetriever) -> None:
    query = 'What does "FINMA" expect about AI governance? (guidance)'
    assert build_match_query(query)
    hits = retriever.search(query, k=5)
    assert any(hit.rule_id == "CH-FIN-001" for hit in hits)


def test_k_limits_results_and_scores_are_ordered(retriever: RuleRetriever) -> None:
    hits = retriever.search("logging monitoring testing documentation", k=2)
    assert len(hits) == 2
    assert hits[0].score >= hits[1].score


def test_evaluate_retrieval_empty_set(retriever: RuleRetriever) -> None:
    metrics = evaluate_retrieval(retriever, [], k=5)
    assert metrics == {
        "n": 0,
        "k": 5,
        "recall_at_k": 0.0,
        "top1_accuracy": 0.0,
        "mrr": 0.0,
        "misses": [],
    }
