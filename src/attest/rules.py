from __future__ import annotations

import json
from pathlib import Path
from typing import Any

WILDCARD = "all"


def load_rule_packs(rules_dir: Path) -> list[dict[str, Any]]:
    packs: list[dict[str, Any]] = []
    for path in sorted(rules_dir.glob("*/*.json")):
        if path.parent.name == "schema":
            continue
        with path.open(encoding="utf-8") as fh:
            pack = json.load(fh)
        pack["_path"] = str(path)
        packs.append(pack)
    if not packs:
        raise FileNotFoundError(f"no rule packs under {rules_dir}")
    return packs


def rule_applies(rule: dict[str, Any], classes: set[str], roles: set[str], as_of: str) -> bool:
    if rule["effective_date"] > as_of:
        return False
    targets = set(rule.get("applies_to", []))
    if WILDCARD not in targets and not (targets & classes):
        return False
    return bool(set(rule.get("roles", [])) & roles)


def applicable_rules(
    packs: list[dict[str, Any]], classes: list[str], roles: list[str], as_of: str
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    out: list[tuple[dict[str, Any], dict[str, Any]]] = []
    cls, rls = set(classes), set(roles)
    for pack in packs:
        for rule in pack["rules"]:
            if rule_applies(rule, cls, rls, as_of):
                out.append((pack, rule))
    return out
