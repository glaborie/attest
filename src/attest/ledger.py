from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def entry_hash(prev_hash: str, payload: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + canonical_json(payload)).encode("utf-8")).hexdigest()


def read_entries(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            entries.append(json.loads(line))
    return entries


def append(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = read_entries(path)
    prev = str(entries[-1]["hash"]) if entries else GENESIS
    entry: dict[str, Any] = {"seq": len(entries) + 1, "prev_hash": prev, "payload": payload}
    entry["hash"] = entry_hash(prev, payload)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(canonical_json(entry) + "\n")
    return entry


def verify(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"ledger not found: {path}"]
    prev = GENESIS
    for index, entry in enumerate(read_entries(path), start=1):
        if entry.get("seq") != index:
            errors.append(f"entry {index}: seq is {entry.get('seq')!r}")
        if entry.get("prev_hash") != prev:
            errors.append(f"entry {index}: prev_hash does not match the previous entry")
        payload = entry.get("payload", {})
        expected = entry_hash(prev, payload)
        if entry.get("hash") != expected:
            errors.append(f"entry {index}: hash mismatch (payload altered or chain broken)")
        # keep walking the expected chain, so an altered entry also flags every later link
        prev = expected
    return errors
