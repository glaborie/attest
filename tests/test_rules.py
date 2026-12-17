from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from attest.rules import applicable_rules, load_rule_packs

ROOT = Path(__file__).resolve().parent.parent
CLASSES = {"high_risk", "high_risk_deployer", "supervised_financial_entity"}
ROLES = {"provider", "deployer", "bank"}


def test_two_packs_vendored() -> None:
    packs = load_rule_packs(ROOT / "rules")
    assert {p["ruleset_id"] for p in packs} == {"EU-AI-ACT-2026", "CH-FINMA-2026"}
    assert sum(len(p["rules"]) for p in packs) == 41


def test_effective_dates_and_roles_are_respected() -> None:
    packs = load_rule_packs(ROOT / "rules")
    ids_now = {
        r["id"] for _, r in applicable_rules(packs, list(CLASSES), list(ROLES), "2026-12-17")
    }
    ids_2028 = {
        r["id"] for _, r in applicable_rules(packs, list(CLASSES), list(ROLES), "2028-01-15")
    }
    assert "EU-LOG-001" not in ids_now
    assert "EU-LOG-001" in ids_2028
    assert "CH-FIN-016" in ids_now
    assert "EU-GPA-001" not in ids_2028
    assert "EU-GPA-002" not in ids_2028


def test_vendored_rules_validate() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "validate.py"), "--quiet"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert result.returncode == 0, result.stdout + result.stderr
