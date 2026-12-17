"""SQLite FTS5 retrieval over the vendored obligation rule packs.

The index is built in memory from `rules/*/*.json`; queries are tokenised, stopwords are
dropped and the remaining terms are OR-ed so a long business question can match on its
domain words. Ranking is BM25 with the rule title weighted highest, then evidence, requirement,
provision and context.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .rules import load_rule_packs

TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ÿ]+")
STOPWORDS = frozenset(
    """a an and are as at be been being but by can could did do does doing for from had has have
    having he her his how i if in into is it its itself may might more most must no nor not of off
    on once only or other our ours out over own same she should so some such than that the their
    theirs them then there these they this those through to too under until up very was we were
    what when where which while who whom why will with would you your yours""".split()
)
BM25_WEIGHTS = (
    0.0,
    4.0,
    1.0,
    2.0,
    2.5,
    1.0,
)  # rule_id, title, provision, requirement, evidence, context


@dataclass(frozen=True)
class RetrievalHit:
    rule_id: str
    provision: str
    score: float


def _tokens(query: str) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for token in TOKEN_RE.findall(query.lower()):
        if len(token) < 2 or token in STOPWORDS or token in seen:
            continue
        seen.add(token)
        out.append(token)
    return out


def build_match_query(query: str) -> str:
    """Return an FTS5 MATCH expression, or an empty string when nothing searchable remains."""
    terms: list[str] = []
    for token in _tokens(query):
        terms.append(f'"{token}"')
        if len(token) >= 4:
            terms.append(f"{token}*")
    return " OR ".join(terms)


def _document(rule: dict[str, Any]) -> tuple[str, str, str, str, str, str]:
    verification = rule.get("verification", {}) or {}
    evidence = " ".join(
        list(verification.get("evidence", []) or [])
        + list(verification.get("methods", []) or [])
        + [str(verification.get("test_hint", "") or "")]
    )
    context = " ".join(
        [
            str(rule.get("instrument", "") or ""),
            str(rule.get("notes", "") or ""),
            " ".join(str(item) for item in (rule.get("conditions", []) or [])),
            " ".join(str(item) for item in (rule.get("applies_to", []) or [])),
            " ".join(str(item) for item in (rule.get("roles", []) or [])),
        ]
    )
    return (
        str(rule["id"]),
        str(rule.get("title", "")),
        str(rule.get("provision", "")),
        str(rule.get("requirement", "")),
        evidence,
        context,
    )


class RuleRetriever:
    def __init__(self, rules_dir: Path):
        self.rules_dir = Path(rules_dir)
        packs = load_rule_packs(self.rules_dir)
        self._conn = sqlite3.connect(":memory:")
        self._conn.execute(
            "CREATE VIRTUAL TABLE rules_fts USING fts5("
            "rule_id UNINDEXED, title, provision, requirement, evidence, context, "
            "tokenize='unicode61 remove_diacritics 2')"
        )
        rows: list[tuple[str, str, str, str, str, str]] = []
        self._provisions: dict[str, str] = {}
        self._rulesets: dict[str, str] = {}
        for pack in packs:
            for rule in pack["rules"]:
                rule_id = str(rule["id"])
                self._provisions[rule_id] = str(rule.get("provision", ""))
                self._rulesets[rule_id] = str(pack["ruleset_id"])
                rows.append(_document(rule))
        self._conn.executemany(
            "INSERT INTO rules_fts(rule_id, title, provision, requirement, evidence, context) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        self._count = len(rows)

    @property
    def rule_count(self) -> int:
        return self._count

    def ruleset_of(self, rule_id: str) -> str:
        return self._rulesets.get(rule_id, "")

    def close(self) -> None:
        self._conn.close()

    def search(self, query: str, k: int = 5) -> list[RetrievalHit]:
        if k <= 0:
            return []
        match = build_match_query(query)
        if not match:
            return []
        cursor = self._conn.execute(
            "SELECT rule_id, bm25(rules_fts, ?, ?, ?, ?, ?, ?) AS rank "
            "FROM rules_fts WHERE rules_fts MATCH ? ORDER BY rank LIMIT ?",
            (*BM25_WEIGHTS, match, k),
        )
        return [
            RetrievalHit(
                rule_id=str(rule_id),
                provision=self._provisions.get(str(rule_id), ""),
                score=round(-float(rank), 6),
            )
            for rule_id, rank in cursor.fetchall()
        ]


def evaluate_retrieval(
    retriever: RuleRetriever, questions: list[dict[str, Any]], k: int = 5
) -> dict[str, Any]:
    """Measure top-k recall, top-1 accuracy and MRR on golden obligation questions."""
    total = len(questions)
    if total == 0:
        return {"n": 0, "k": k, "recall_at_k": 0.0, "top1_accuracy": 0.0, "mrr": 0.0, "misses": []}
    recalled = 0
    top1 = 0
    reciprocal = 0.0
    misses: list[str] = []
    for row in questions:
        results = [hit.rule_id for hit in retriever.search(str(row["question"]), k=k)]
        expected = [str(rule_id) for rule_id in row["expected_rule_ids"]]
        ranks = [results.index(rule_id) + 1 for rule_id in expected if rule_id in results]
        if ranks:
            recalled += 1
            best = min(ranks)
            reciprocal += 1.0 / best
            if best == 1:
                top1 += 1
        else:
            misses.append(str(row["id"]))
    return {
        "n": total,
        "k": k,
        "recall_at_k": recalled / total,
        "top1_accuracy": top1 / total,
        "mrr": reciprocal / total,
        "misses": misses,
    }
