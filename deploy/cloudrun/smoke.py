#!/usr/bin/env python3
"""Smoke check for a deployed Attest demo: health, counts, ledger hash and citation text."""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from collections.abc import Callable
from typing import Any

EXPECTED_PACK_ID = "attest-demo-bank-cv-screening-9007cb43"
EXPECTED_DIGEST = "9007cb43201f37c278044ac6daa914473e61246939526674fbbe266a938bfbbc"
EXPECTED_LEDGER_HASH = "c143e99d92a929c8fb13e9114f885c917b84c354e57f63f63f2eb25963817c7a"
EXPECTED_COUNTS = {
    "proven_by_scan": 10,
    "attested_by_document": 18,
    "gap": 0,
    "missing": 7,
    "not_applicable": 4,
}

Fetch = Callable[[str, float], bytes]


def fetch(url: str, timeout: float) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # nosec B310
        return bytes(response.read())


def check_health(body: bytes) -> dict[str, Any]:
    health = json.loads(body.decode("utf-8"))
    assert health.get("ok") is True, f"health not ok: {health}"
    assert health.get("pack_id") == EXPECTED_PACK_ID, f"unexpected pack: {health}"
    assert health.get("obligations") == 39, f"expected 39 obligations: {health}"
    assert health.get("ledger_verified") is True, f"ledger not verified: {health}"
    return dict(health)


def check_page(body: bytes) -> None:
    text = body.decode("utf-8")
    assert 'id="count-all">39<' in text, "total count missing"
    for status, expected in EXPECTED_COUNTS.items():
        assert f'id="count-{status}">{expected}<' in text, f"count {status} missing"
    assert "Chain verified" in text, "ledger status missing on page"
    assert "Alpenrose Bank AG (fictional)" in text, "client missing on page"
    assert "fictional demo client" in text, "disclaimer missing on page"
    assert "EU-LOG-001" in text, "obligation content missing on page"


def check_ledger(body: bytes) -> dict[str, Any]:
    ledger = json.loads(body.decode("utf-8"))
    assert ledger.get("available") is True, f"ledger unavailable: {ledger}"
    assert ledger.get("verified") is True, f"ledger not verified: {ledger}"
    assert ledger.get("entry_hash") == EXPECTED_LEDGER_HASH, (
        f"unexpected ledger hash: {ledger.get('entry_hash')}"
    )
    assert int(ledger.get("entries", 0)) >= 1, f"no ledger entries: {ledger}"
    return dict(ledger)


def check_pack(body: bytes) -> dict[str, Any]:
    pack = json.loads(body.decode("utf-8"))
    assert pack.get("pack_id") == EXPECTED_PACK_ID, f"unexpected pack id: {pack.get('pack_id')}"
    assert pack.get("content_digest") == EXPECTED_DIGEST, "digest mismatch"
    assert len(pack.get("findings", [])) == 39, "expected 39 findings"
    summary = pack.get("summary", {})
    for key, expected in EXPECTED_COUNTS.items():
        assert summary.get(key) == expected, f"summary {key}: {summary.get(key)} != {expected}"
    assert pack.get("ledger", {}).get("verified") is True, "pack ledger block not verified"
    return dict(pack)


def run_smoke(
    base_url: str,
    *,
    fetcher: Fetch = fetch,
    deadline_s: float = 60.0,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    base = base_url.rstrip("/")
    start = clock()
    deadline = start + deadline_s
    last_error: Exception | None = None
    health: dict[str, Any] | None = None
    while clock() < deadline:
        remaining = max(1.0, deadline - clock())
        try:
            health = check_health(fetcher(f"{base}/health", min(remaining, 60.0)))
            break
        except Exception as exc:  # network or cold-start 5xx before first instance is up
            last_error = exc
            sleep(min(2.0, max(0.0, deadline - clock())))
    if health is None:
        raise AssertionError(f"smoke failed within {deadline_s}s: {last_error}")
    check_page(fetcher(f"{base}/", deadline - clock() if deadline > clock() else 1.0))
    ledger = check_ledger(fetcher(f"{base}/download/ledger.json", 10.0))
    pack = check_pack(fetcher(f"{base}/download/pack.json", 10.0))
    elapsed = clock() - start
    return {
        "url": base,
        "health": health,
        "ledger_hash": ledger["entry_hash"],
        "obligations": len(pack["findings"]),
        "elapsed_s": round(elapsed, 2),
    }


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: smoke.py BASE_URL", file=sys.stderr)
        return 2
    result = run_smoke(args[0])
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
