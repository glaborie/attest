from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import yaml

from attest.rules import applicable_rules, load_rule_packs

ROOT = Path(__file__).resolve().parent.parent
ROOT_QUESTION_FILE = ROOT / "golden" / "obligation_questions.jsonl"
SCOPE = yaml.safe_load(
    (ROOT / "scenarios" / "demo-bank-cv-screening" / "scope.yaml").read_text(encoding="utf-8")
)
RULE_ID_RE = re.compile(r"\b(?:EU|CH)-[A-Z0-9]+-\d{3}\b")


def load_questions() -> list[dict]:
    return [
        json.loads(line)
        for line in ROOT_QUESTION_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def applicable_rule_ids() -> set[str]:
    packs = load_rule_packs(ROOT / "rules")
    return {
        rule["id"]
        for _, rule in applicable_rules(packs, SCOPE["classes"], SCOPE["roles"], SCOPE["as_of"])
    }


def test_golden_file_has_80_valid_rows_in_sequence() -> None:
    rows = load_questions()
    assert len(rows) == 80
    assert [row["id"] for row in rows] == [f"Q-{index:03d}" for index in range(1, 81)]
    for row in rows:
        assert set(row) == {"id", "question", "expected_rule_ids", "lang", "notes"}
        assert row["lang"] == "en"
        assert isinstance(row["notes"], str) and row["notes"].strip()
        assert isinstance(row["question"], str) and len(row["question"]) >= 30
        assert isinstance(row["expected_rule_ids"], list) and row["expected_rule_ids"]
        assert all(isinstance(rule_id, str) for rule_id in row["expected_rule_ids"])


def test_questions_are_unique_and_do_not_leak_identifiers() -> None:
    rows = load_questions()
    normalized = [re.sub(r"[^a-z0-9]+", " ", row["question"].lower()).strip() for row in rows]
    assert len(set(normalized)) == len(rows)
    for row in rows:
        question = row["question"]
        assert not RULE_ID_RE.search(question), row["id"]
        lowered = question.lower()
        assert "art." not in lowered, row["id"]
        assert "annex" not in lowered, row["id"]


def test_labels_exist_in_packs_and_are_applicable() -> None:
    applicable = applicable_rule_ids()
    rows = load_questions()
    for row in rows:
        unknown = set(row["expected_rule_ids"]) - applicable
        assert not unknown, (row["id"], unknown)
    # 78 single-rule rows cover every applicable rule exactly twice; two cross-rule rows add extras
    single = [row["expected_rule_ids"][0] for row in rows if len(row["expected_rule_ids"]) == 1]
    counts = Counter(single)
    assert len(single) == 78
    assert set(counts) == applicable
    assert all(count == 2 for count in counts.values())
    multi = [row for row in rows if len(row["expected_rule_ids"]) > 1]
    assert len(multi) == 2
