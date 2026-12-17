#!/usr/bin/env python3
"""Validate every ruleset in rules/ against the JSON Schema, then run semantic checks
that a schema cannot express.

Usage:  python tools/validate.py [--quiet]
Exit:   0 = all packs valid, 1 = at least one error.
"""

from __future__ import annotations

import argparse
import copy
import json
import pathlib
import sys
from collections import Counter, defaultdict

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    sys.exit("jsonschema is required: pip install jsonschema")

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "rules" / "schema"
MECHANICAL = {
    "static_analysis",
    "config_inspection",
    "runtime_behavioral",
    "log_inspection",
    "output_inspection",
    "registry_lookup",
    "telemetry_review",
}
BASE = "https://ai-compliance-pentest/schema/"


def load(p: pathlib.Path) -> dict:
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def build_validators():
    """Inline the rule schema into the ruleset schema.

    The $ref is kept in the shipped JSON for tooling that resolves it, but
    validating through a registry adds a resolution layer for no benefit here.
    """
    rule_schema = load(SCHEMA / "rule.schema.json")
    ruleset_schema = load(SCHEMA / "ruleset.schema.json")
    inlined = copy.deepcopy(rule_schema)
    inlined.pop("$id", None)
    inlined.pop("$schema", None)
    resolved = copy.deepcopy(ruleset_schema)
    resolved["properties"]["rules"]["items"] = inlined
    fmt = FormatChecker()
    return (
        Draft202012Validator(rule_schema, format_checker=fmt),
        Draft202012Validator(resolved, format_checker=fmt),
    )


def semantic_errors(rs: dict) -> list[str]:
    """Checks the schema cannot make: internal consistency of a compliance claim."""
    errs, ids = [], {}
    for r in rs["rules"]:
        rid, v = r["id"], r["verification"]
        if rid in ids:
            errs.append(f"duplicate rule id {rid}")
        ids[rid] = r
        methods = set(v["methods"])
        if v["automatable"] == "none" and methods - {"document_review", "interview"}:
            errs.append(
                f"{rid}: automatable=none but claims mechanical methods {methods - {'document_review', 'interview'}}"
            )
        if v["automatable"] == "full" and not methods & MECHANICAL:
            errs.append(f"{rid}: automatable=full but no mechanical method")
        if v["automatable"] == "conditional" and not r.get("conditions"):
            errs.append(f"{rid}: automatable=conditional requires a conditions entry")
        if (r["severity"] == "context") != (r["weight"] == 0):
            errs.append(f"{rid}: severity=context must pair with weight 0 and vice versa")
        if r["citation_precision"] == "exact" and len(r["provision"]) < 4:
            errs.append(f"{rid}: citation_precision=exact with a thin provision '{r['provision']}'")
        if r["citation_precision"] == "instrument_level" and not r.get("notes"):
            errs.append(
                f"{rid}: instrument_level citation must carry a notes entry saying what is unverified"
            )
        if (
            r["bindingness"] == "supervisory_expectation"
            and "expectation" not in (r.get("notes") or "").lower()
            and "guidance" not in (r.get("notes") or "").lower()
        ):
            errs.append(
                f"{rid}: supervisory_expectation rule must state in notes that it is not binding law"
            )
        if r["effective_date"] > rs["last_verified"] and r["severity"] != "context":
            pass  # future-dated rules are legitimate; they encode pending obligations
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    rule_v, ruleset_v = build_validators()
    packs = sorted(p for p in ROOT.glob("rules/*/*.json") if p.parent.name != "schema")
    if not packs:
        print("no rulesets found under rules/*/")
        return 1

    total_errors, rows, seen_ids = 0, [], defaultdict(list)
    for p in packs:
        rel = p.relative_to(ROOT)
        try:
            rs = load(p)
        except json.JSONDecodeError as e:
            print(f"FAIL {rel}: invalid JSON at line {e.lineno}: {e.msg}")
            total_errors += 1
            continue

        errs = [
            f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
            for e in ruleset_v.iter_errors(rs)
        ]
        if not errs:
            errs += semantic_errors(rs)
        for r in rs.get("rules", []):
            for e in rule_v.iter_errors(r):
                errs.append(f"rule {r.get('id', '?')}: {e.message}")
            seen_ids[r.get("id")].append(str(rel))

        counts = Counter(r["verification"]["automatable"] for r in rs.get("rules", []))
        rows.append((str(rel), len(rs.get("rules", [])), counts))
        if errs:
            total_errors += len(errs)
            print(f"FAIL {rel} ({len(errs)} error(s))")
            for e in errs[:20]:
                print(f"   - {e}")
        elif not args.quiet:
            print(f"  ok {rel}  {len(rs['rules'])} rules")

    for rid, where in seen_ids.items():
        if rid and len(where) > 1:
            print(f"NOTE rule id {rid} appears in {where}")
            total_errors += 1

    if not args.quiet:
        print(
            "\n{:44} {:>5}  {:>5} {:>8} {:>5} {:>4}".format(
                "ruleset", "rules", "full", "partial", "none", "cond"
            )
        )
        for rel, n, c in rows:
            print(
                "{:44} {:>5}  {:>5} {:>8} {:>5} {:>4}".format(
                    rel, n, c["full"], c["partial"], c["none"], c["conditional"]
                )
            )
        agg = Counter()
        for _, _, c in rows:
            agg.update(c)
        tot = sum(agg.values())
        mechanical = agg["full"] + agg["partial"] + agg["conditional"]
        print(
            f"\n{tot} rules total | {agg['full']} fully automatable | "
            f"{mechanical}/{tot} ({mechanical * 100 // tot}%) yield machine evidence"
        )
        print("The remainder must be reported as organisational evidence, never scored as tested.")

    print("\n" + ("PASS" if total_errors == 0 else f"FAILED with {total_errors} error(s)"))
    return 0 if total_errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
