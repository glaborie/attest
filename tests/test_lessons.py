from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("attest_lessons", ROOT / "tools" / "lessons.py")
assert SPEC is not None and SPEC.loader is not None
lessons = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(lessons)


def test_current_ledger_validates_and_markdown_is_in_sync() -> None:
    assert lessons.validate_records(lessons.load()) == []
    assert lessons.check() == []


def test_invalid_records_are_rejected() -> None:
    errors = lessons.validate_records(
        [
            {
                "id": "X",
                "date": "not-a-date",
                "area": "unknown",
                "trigger": "",
                "lesson": "short",
                "change": "",
            }
        ]
    )
    assert any("id" in e for e in errors)
    assert any("date" in e for e in errors)
    assert any("area" in e for e in errors)
    assert any("lesson" in e for e in errors)
    assert any("change" in e for e in errors)


def test_duplicate_ids_are_rejected() -> None:
    row = lessons.load()[0]
    errors = lessons.validate_records([row, row])
    assert any("duplicate id" in e for e in errors)


def test_next_id_increments() -> None:
    assert lessons.next_id([]) == "L-0001"
    assert lessons.next_id([{"id": "L-0007"}]) == "L-0008"


def test_check_detects_markdown_drift(tmp_path: Path) -> None:
    records = lessons.load()
    fresh = tmp_path / "LESSONS.md"
    fresh.write_text(lessons.render_markdown(records), encoding="utf-8")
    assert lessons.check(lessons.LESSONS_FILE, fresh) == []
    stale = tmp_path / "stale.md"
    stale.write_text("# stale\n", encoding="utf-8")
    errors = lessons.check(lessons.LESSONS_FILE, stale)
    assert any("out of date" in e for e in errors)
