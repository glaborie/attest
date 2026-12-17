#!/usr/bin/env python3
"""Append-only lessons ledger for Attest: add, validate, render and check.

A lesson is only kept when it names a durable change (test, checker, tool, doc rule).
Usage:
  uv run python tools/lessons.py add --area qa --trigger "..." --lesson "..." --change "..."
  uv run python tools/lessons.py validate
  uv run python tools/lessons.py render
  uv run python tools/lessons.py check
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LESSONS_FILE = ROOT / "lessons" / "lessons.jsonl"
LESSONS_MD = ROOT / "LESSONS.md"
AREAS = ("engine", "rules", "ci", "qa", "docs", "agents", "deployment", "process")
REQUIRED = ("id", "date", "area", "trigger", "lesson", "change")
ID_RE = re.compile(r"^L-\d{4}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def load(path: Path = LESSONS_FILE) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _bad_date(value: str) -> bool:
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return True
    return False


def validate_records(records: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for index, row in enumerate(records, start=1):
        if not isinstance(row, dict):
            errors.append(f"row {index}: not an object")
            continue
        for key in REQUIRED:
            if not isinstance(row.get(key), str) or not row.get(key, "").strip():
                errors.append(f"row {index}: missing or empty {key}")
        rule_id = row.get("id")
        if isinstance(rule_id, str):
            if not ID_RE.match(rule_id):
                errors.append(f"row {index}: id {rule_id!r} must match L-NNNN")
            if rule_id in seen:
                errors.append(f"row {index}: duplicate id {rule_id!r}")
            seen.add(rule_id)
        date = row.get("date")
        if isinstance(date, str) and (not DATE_RE.match(date) or _bad_date(date)):
            errors.append(f"row {index}: bad date {date!r}")
        area = row.get("area")
        if isinstance(area, str) and area not in AREAS:
            errors.append(f"row {index}: area {area!r} not in {AREAS}")
        links = row.get("links", [])
        if not isinstance(links, list) or not all(isinstance(x, str) for x in links):
            errors.append(f"row {index}: links must be a list of strings")
        if isinstance(row.get("lesson"), str) and len(row["lesson"]) < 20:
            errors.append(f"row {index}: lesson is too short to be useful")
        if isinstance(row.get("change"), str) and len(row["change"]) < 10:
            errors.append(f"row {index}: change must name the durable fix")
    return errors


def next_id(records: list[dict[str, Any]]) -> str:
    used = [
        int(str(row["id"]).split("-")[1]) for row in records if ID_RE.match(str(row.get("id", "")))
    ]
    return f"L-{max(used, default=0) + 1:04d}"


def add_record(
    area: str,
    trigger: str,
    lesson: str,
    change: str,
    links: list[str] | None = None,
    date: str | None = None,
    path: Path = LESSONS_FILE,
) -> dict[str, Any]:
    if area not in AREAS:
        raise ValueError(f"area must be one of {AREAS}")
    records = load(path)
    record = {
        "id": next_id(records),
        "date": date or dt.date.today().isoformat(),
        "area": area,
        "trigger": trigger.strip(),
        "lesson": lesson.strip(),
        "change": change.strip(),
        "links": list(links or []),
    }
    candidate = [*records, record]
    errors = validate_records(candidate)
    if errors:
        raise ValueError("; ".join(errors))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def _esc(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(records: list[dict[str, Any]]) -> str:
    lines = [
        "# Lessons learned",
        "",
        "Generated from `lessons/lessons.jsonl` by `tools/lessons.py render`. Do not edit by hand.",
        "",
        "| ID | Date | Area | Lesson | Durable change |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in sorted(records, key=lambda item: str(item["id"])):
        links = " ".join(row.get("links") or [])
        change = _esc(row["change"]) + (f" ({links})" if links else "")
        lines.append(
            f"| {row['id']} | {row['date']} | {row['area']} | {_esc(row['lesson'])} | {change} |"
        )
    lines += [
        "",
        "## How to add a lesson",
        "",
        "```bash",
        'uv run python tools/lessons.py add --area qa --trigger "what happened" '
        '--lesson "what to remember" --change "the durable fix" --links "#12"',
        "```",
        "",
        "A lesson without a durable change (test, checker, tool, doc rule) is rejected. "
        "See `docs/adr/0004-self-improvement-loop.md`.",
        "",
    ]
    return "\n".join(lines)


def check(path: Path = LESSONS_FILE, md_path: Path = LESSONS_MD) -> list[str]:
    records = load(path)
    errors = validate_records(records)
    if not records:
        errors.append("lessons file is empty or missing")
    if errors:
        return errors
    expected = render_markdown(records)
    if not md_path.is_file():
        return ["LESSONS.md is missing; run: python tools/lessons.py render"]
    if md_path.read_text(encoding="utf-8") != expected:
        return ["LESSONS.md is out of date; run: python tools/lessons.py render"]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Attest lessons ledger")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "render", "check"):
        sub.add_parser(name)
    add = sub.add_parser("add")
    add.add_argument("--area", required=True, choices=AREAS)
    add.add_argument("--trigger", required=True)
    add.add_argument("--lesson", required=True)
    add.add_argument("--change", required=True)
    add.add_argument("--links", default="")
    add.add_argument("--date", default=None)
    args = parser.parse_args(argv)

    if args.command == "add":
        links = [item.strip() for item in args.links.split(",") if item.strip()]
        record = add_record(args.area, args.trigger, args.lesson, args.change, links, args.date)
        LESSONS_MD.write_text(render_markdown(load()), encoding="utf-8")
        print(json.dumps(record, ensure_ascii=False))
        return 0
    if args.command == "render":
        records = load()
        errors = validate_records(records)
        if not errors:
            LESSONS_MD.write_text(render_markdown(records), encoding="utf-8")
            print(f"rendered {len(records)} lessons to {LESSONS_MD.name}")
            return 0
    elif args.command == "validate":
        errors = validate_records(load())
    else:
        errors = check()

    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        return 1
    print("lessons ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
