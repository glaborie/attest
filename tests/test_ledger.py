from __future__ import annotations

import json
from pathlib import Path

from attest.cli import main
from attest.ledger import GENESIS, append, verify

ROOT = Path(__file__).resolve().parent.parent


def test_chain_appends_and_verifies(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    first = append(path, {"pack_id": "p1", "content_digest": "a" * 64})
    second = append(path, {"pack_id": "p2", "content_digest": "b" * 64})
    assert first["seq"] == 1 and second["seq"] == 2
    assert first["prev_hash"] == GENESIS
    assert second["prev_hash"] == first["hash"]
    assert verify(path) == []


def test_tampering_is_detected(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    append(path, {"pack_id": "p1"})
    append(path, {"pack_id": "p2"})
    lines = path.read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[0])
    entry["payload"]["pack_id"] = "evil"
    lines[0] = json.dumps(entry, sort_keys=True, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    errors = verify(path)
    assert any("hash mismatch" in e for e in errors)
    assert any("prev_hash" in e for e in errors)


def test_cli_end_to_end(tmp_path: Path) -> None:
    out = tmp_path / "demo"
    ledger = tmp_path / "ledger.jsonl"
    result = main(
        [
            "evaluate",
            "--scenario",
            str(ROOT / "scenarios" / "demo-bank-cv-screening"),
            "--rules",
            str(ROOT / "rules"),
            "--out",
            str(out),
            "--ledger",
            str(ledger),
            "--generated-at",
            "2028-01-15T12:00:00Z",
        ]
    )
    assert result == 0
    assert (tmp_path / "demo.pack.json").is_file()
    assert (tmp_path / "demo.pack.md").is_file()
    stored = json.loads((tmp_path / "demo.pack.json").read_text(encoding="utf-8"))
    assert stored["ledger"]["seq"] == 1
    assert main(["verify-ledger", "--ledger", str(ledger)]) == 0
