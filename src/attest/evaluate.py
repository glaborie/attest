from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .checkers import CHECKERS
from .evidence import Bundle
from .models import Finding, Pack, Status
from .rules import applicable_rules, load_rule_packs

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "context": 4}


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _finding(
    pack_meta: dict[str, Any],
    rule: dict[str, Any],
    *,
    status: Status,
    reason: str,
    criteria: list[Any] | None = None,
    attestations: list[Any] | None = None,
    remediation: str | None = None,
) -> Finding:
    return Finding.model_validate(
        {
            "rule_id": rule["id"],
            "ruleset": pack_meta["ruleset_id"],
            "title": rule["title"],
            "provision": rule["provision"],
            "instrument": rule.get("instrument", ""),
            "requirement": rule["requirement"],
            "severity": rule["severity"],
            "effective_date": rule["effective_date"],
            "automatable": rule["verification"]["automatable"],
            "status": status,
            "reason": reason,
            "criteria": criteria or [],
            "attestations": attestations or [],
            "remediation": remediation,
            "source": rule.get("source", ""),
            "notes": rule.get("notes"),
        }
    )


def evaluate(
    bundle: Bundle,
    rules_dir: Path,
    *,
    as_of: str | None = None,
    generated_at: str | None = None,
) -> Pack:
    scope = bundle.scope
    as_of = as_of or str(scope["as_of"])
    classes = list(scope.get("classes", []))
    roles = list(scope.get("roles", []))
    exclusions: dict[str, str] = scope.get("exclusions", {}) or {}
    attestation_map: dict[str, list[str]] = scope.get("attestations", {}) or {}
    packs = load_rule_packs(rules_dir)
    findings: list[Finding] = []
    rulesets: list[str] = []

    for pack_meta, rule in applicable_rules(packs, classes, roles, as_of):
        ruleset = pack_meta["ruleset_id"]
        if ruleset not in rulesets:
            rulesets.append(ruleset)
        rule_id = rule["id"]

        if rule_id in exclusions:
            findings.append(
                _finding(
                    pack_meta, rule, status=Status.NOT_APPLICABLE, reason=str(exclusions[rule_id])
                )
            )
            continue

        checker = CHECKERS.get(rule_id)
        if checker is not None:
            criteria = checker.fn(bundle)
            passed = all(c.passed for c in criteria)
            required_docs = list(checker.requires_docs)
            docs_ok = all(bundle.is_attested(p) for p in required_docs)
            attestations = [
                a
                for a in (bundle.attestation(p) for p in required_docs)
                if a is not None and bundle.is_attested(a.path)
            ]
            if not passed:
                failed = [c for c in criteria if not c.passed]
                findings.append(
                    _finding(
                        pack_meta,
                        rule,
                        status=Status.GAP,
                        reason="Machine-checkable criteria failed: "
                        + ", ".join(c.criterion for c in failed),
                        criteria=criteria,
                        attestations=attestations,
                        remediation="Fix and re-collect evidence: "
                        + "; ".join(f"{c.criterion}: {c.detail}" for c in failed),
                    )
                )
            elif docs_ok or rule["verification"]["automatable"] == "full":
                reason = "All machine-checkable criteria passed"
                reason += (
                    "; required attestation documents verified"
                    if required_docs
                    else "; rule is fully machine-checkable"
                )
                findings.append(
                    _finding(
                        pack_meta,
                        rule,
                        status=Status.PROVEN_BY_SCAN,
                        reason=reason,
                        criteria=criteria,
                        attestations=attestations,
                    )
                )
            else:
                missing_docs = [p for p in required_docs if not bundle.is_attested(p)]
                findings.append(
                    _finding(
                        pack_meta,
                        rule,
                        status=Status.MISSING,
                        reason="Machine criteria passed but required attestation is missing: "
                        + ", ".join(missing_docs),
                        criteria=criteria,
                        attestations=attestations,
                        remediation="Attach, sign and hash the missing document(s): "
                        + ", ".join(missing_docs),
                    )
                )
            continue

        docs = list(attestation_map.get(rule_id, []) or [])
        attested = [
            a
            for a in (bundle.attestation(p) for p in docs)
            if a is not None and bundle.is_attested(a.path)
        ]
        missing = [p for p in docs if not bundle.is_attested(p)]
        if docs and not missing:
            findings.append(
                _finding(
                    pack_meta,
                    rule,
                    status=Status.ATTESTED_BY_DOCUMENT,
                    reason="All required documents are present, hash-verified and signed by a named role",
                    attestations=attested,
                )
            )
        elif docs:
            findings.append(
                _finding(
                    pack_meta,
                    rule,
                    status=Status.MISSING,
                    reason="Attested document(s) missing or not verified: " + ", ".join(missing),
                    attestations=attested,
                    remediation="Provide, sign and add to the manifest: " + ", ".join(missing),
                )
            )
        else:
            findings.append(
                _finding(
                    pack_meta,
                    rule,
                    status=Status.MISSING,
                    reason="No machine evidence or attested document is mapped to this obligation",
                    remediation="Produce and attest the evidence the rule lists, or add a checker when it is machine-checkable",
                )
            )

    findings.sort(key=lambda f: (SEVERITY_RANK.get(f.severity, 9), f.ruleset, f.rule_id))
    summary = {s.value: 0 for s in Status}
    for finding in findings:
        summary[finding.status.value] += 1

    system_name = str(bundle.system.get("system", {}).get("name", scope.get("system_name", "")))
    client = str(scope.get("client", bundle.system.get("client", "")))
    scenario = bundle.root.name
    content_payload = {
        "scenario": scenario,
        "client": client,
        "system_name": system_name,
        "as_of": as_of,
        "roles": roles,
        "classes": classes,
        "rulesets": rulesets,
        "summary": summary,
        "findings": [f.model_dump(mode="json") for f in findings],
    }
    digest = _digest(content_payload)
    generated = generated_at or (
        datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    )
    return Pack(
        pack_id=f"attest-{scenario}-{digest[:8]}",
        scenario=scenario,
        client=client,
        system_name=system_name,
        as_of=as_of,
        generated_at=generated,
        roles=roles,
        classes=classes,
        rulesets=rulesets,
        content_digest=digest,
        summary=summary,
        findings=findings,
    )
