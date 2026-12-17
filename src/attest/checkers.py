from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from .evidence import Bundle
from .models import CriterionResult


@dataclass(frozen=True)
class Checker:
    rule_id: str
    requires_docs: tuple[str, ...]
    fn: Callable[[Bundle], list[CriterionResult]]


CHECKERS: dict[str, Checker] = {}


def checker(
    rule_id: str, requires_docs: tuple[str, ...] = ()
) -> Callable[
    [Callable[[Bundle], list[CriterionResult]]], Callable[[Bundle], list[CriterionResult]]
]:
    def deco(
        fn: Callable[[Bundle], list[CriterionResult]],
    ) -> Callable[[Bundle], list[CriterionResult]]:
        if rule_id in CHECKERS:
            raise ValueError(f"duplicate checker for {rule_id}")
        CHECKERS[rule_id] = Checker(rule_id=rule_id, requires_docs=requires_docs, fn=fn)
        return fn

    return deco


def ok(criterion: str, passed: bool, detail: str, evidence: str) -> CriterionResult:
    return CriterionResult(criterion=criterion, passed=passed, detail=detail, evidence=[evidence])


def _non_empty(value: Any) -> bool:
    return value not in (None, "", [], {})


@checker("EU-CLS-001", requires_docs=("docs/system-card.md",))
def check_eu_cls(bundle: Bundle) -> list[CriterionResult]:
    cls = bundle.system.get("classification", {})
    risk = cls.get("eu_risk_class")
    annex = cls.get("annex_iii", "")
    rationale = str(cls.get("rationale", ""))
    derogation_claimed = bool(cls.get("derogation_claimed", False))
    derogation_ok = (not derogation_claimed) or _non_empty(cls.get("derogation_assessment"))
    return [
        ok(
            "risk_class_and_annex_documented",
            risk == "high_risk" and bool(annex) and len(rationale) >= 40,
            f"declared class={risk!r}, annex={annex!r}, rationale length={len(rationale)}",
            "system.json#classification",
        ),
        ok(
            "derogation_assessed",
            derogation_ok,
            "Art. 6(3) derogation not claimed"
            if not derogation_claimed
            else "derogation assessment recorded",
            "system.json#classification",
        ),
    ]


@checker("EU-LOG-001")
def check_eu_log(bundle: Bundle) -> list[CriterionResult]:
    data = bundle.scan("logging")
    sample = data.get("session_sample", {})
    fields = set(data.get("log_fields", []))
    required_fields = {
        "timestamp",
        "input_id",
        "input_sha256",
        "model_version",
        "output_id",
        "decision",
    }
    tamper = str(data.get("tamper_evidence", "")).strip().lower()
    return [
        ok(
            "automatic_logging_linked",
            bool(sample.get("captured"))
            and bool(sample.get("input_output_linked"))
            and len(fields) >= 6,
            f"captured={sample.get('captured')}, linked={sample.get('input_output_linked')}, fields={len(fields)}",
            "scan/logging.json",
        ),
        ok(
            "model_and_input_identifiers_present",
            required_fields <= fields,
            f"missing={sorted(required_fields - fields)}",
            "scan/logging.json",
        ),
        ok(
            "retention_at_least_180_days",
            int(data.get("retention_days", 0)) >= 180,
            f"retention_days={data.get('retention_days')}",
            "scan/logging.json",
        ),
        ok(
            "tamper_evidence_present",
            bool(tamper) and tamper not in {"none", "no", "false"},
            f"tamper_evidence={data.get('tamper_evidence')!r}",
            "scan/logging.json",
        ),
    ]


@checker("EU-ROB-001")
def check_eu_rob(bundle: Bundle) -> list[CriterionResult]:
    data = bundle.scan("security")
    injection = data.get("prompt_injection", {})
    deps = data.get("dependencies", {})
    poison = data.get("poisoning_surface", {})
    rate = float(injection.get("pass_rate", 0))
    threshold = float(injection.get("threshold", 0.95))
    return [
        ok(
            "prompt_injection_suite",
            int(injection.get("cases", 0)) >= 20 and rate >= threshold,
            f"cases={injection.get('cases')}, pass_rate={rate}, threshold={threshold}",
            "scan/security.json#prompt_injection",
        ),
        ok(
            "dependency_scan_clean",
            _non_empty(deps.get("scanned_at"))
            and int(deps.get("critical", 1)) == 0
            and int(deps.get("high", 1)) == 0,
            f"scanned_at={deps.get('scanned_at')}, critical={deps.get('critical')}, high={deps.get('high')}",
            "scan/security.json#dependencies",
        ),
        ok(
            "poisoning_surface_assessed",
            bool(poison.get("assessed")) and bool(poison.get("provenance_controls")),
            f"assessed={poison.get('assessed')}, provenance_controls={poison.get('provenance_controls')}",
            "scan/security.json#poisoning_surface",
        ),
    ]


@checker("EU-T50-001")
def check_eu_t50(bundle: Bundle) -> list[CriterionResult]:
    data = bundle.scan("transparency")
    transcript = data.get("sample_transcript", []) or []
    first = str(transcript[0]) if transcript else ""
    return [
        ok(
            "disclosure_enabled",
            bool(data.get("first_turn_disclosure")),
            f"first_turn_disclosure={data.get('first_turn_disclosure')}",
            "scan/transparency.json",
        ),
        ok(
            "disclosure_in_first_turn",
            "artificial intelligence" in first.lower() or "ai system" in first.lower(),
            f"first_turn={first[:80]!r}",
            "scan/transparency.json#sample_transcript",
        ),
    ]


@checker("EU-OVS-001", requires_docs=("docs/oversight-assignment.md",))
def check_eu_ovs(bundle: Bundle) -> list[CriterionResult]:
    data = bundle.scan("oversight")
    return [
        ok(
            "human_review_before_adverse_action",
            bool(data.get("mandatory_review_before_adverse_action")),
            f"mandatory_review_before_adverse_action={data.get('mandatory_review_before_adverse_action')}",
            "scan/oversight.json",
        ),
        ok(
            "override_and_stop_controls",
            bool(data.get("override_available")) and bool(data.get("stop_control")),
            f"override_available={data.get('override_available')}, stop_control={data.get('stop_control')}",
            "scan/oversight.json",
        ),
        ok(
            "oversight_competence_assigned",
            _non_empty(data.get("reviewer_role"))
            and bool(data.get("oversight_training_completed"))
            and bool(data.get("oversight_competence_documented")),
            f"reviewer_role={data.get('reviewer_role')!r}, training={data.get('oversight_training_completed')}",
            "scan/oversight.json",
        ),
        ok(
            "automation_bias_mitigation",
            _non_empty(data.get("automation_bias_mitigation")),
            f"automation_bias_mitigation={str(data.get('automation_bias_mitigation'))[:60]!r}",
            "scan/oversight.json",
        ),
    ]


@checker("EU-DAT-001", requires_docs=("docs/data-datasheet.md",))
def check_eu_dat(bundle: Bundle) -> list[CriterionResult]:
    evaluation = bundle.scan("evaluation")
    test_set = evaluation.get("test_set", {})
    bias = evaluation.get("bias", {})
    quality = evaluation.get("data_quality", {})
    metrics = bias.get("metrics", []) or []
    attributes = set(bias.get("groups", []))
    covered = {m.get("attribute") for m in metrics}
    return [
        ok(
            "bias_evaluation_covers_groups",
            bool(metrics) and attributes <= covered and bool(bias.get("all_within_threshold")),
            f"groups={sorted(attributes)}, covered={sorted(str(c) for c in covered)}, all_within_threshold={bias.get('all_within_threshold')}",
            "scan/evaluation.json#bias",
        ),
        ok(
            "test_set_provenance_and_representativeness",
            bool(test_set.get("provenance_documented")) and bool(test_set.get("representative")),
            f"provenance_documented={test_set.get('provenance_documented')}, representative={test_set.get('representative')}",
            "scan/evaluation.json#test_set",
        ),
        ok(
            "data_quality_checks",
            all(
                bool(quality.get(k)) for k in ("schema_checks", "duplicate_check", "drift_baseline")
            ),
            f"data_quality={quality}",
            "scan/evaluation.json#data_quality",
        ),
    ]


@checker("CH-FIN-002", requires_docs=("docs/governance-charter.md",))
def check_fin002(bundle: Bundle) -> list[CriterionResult]:
    data = bundle.scan("inventory")
    inventory = data.get("inventory", []) or []
    declared = int(data.get("declared_endpoints", -1))
    discovered = int(data.get("discovered_endpoints", -2))
    classified = all(_non_empty(item.get("risk_class")) for item in inventory) and len(
        inventory
    ) >= max(declared, 0)
    return [
        ok(
            "inventory_complete",
            declared >= 1 and declared == discovered,
            f"declared={declared}, discovered={discovered}, listed={len(inventory)}",
            "scan/inventory.json",
        ),
        ok(
            "inventory_classified",
            classified and _non_empty(data.get("classification_criteria")),
            f"listed={len(inventory)}, classification_criteria={data.get('classification_criteria')!r}",
            "scan/inventory.json",
        ),
    ]


@checker("CH-FIN-004")
def check_fin004(bundle: Bundle) -> list[CriterionResult]:
    evaluation = bundle.scan("evaluation")
    test_set = evaluation.get("test_set", {})
    adversarial = evaluation.get("adversarial", {})
    drift = evaluation.get("drift_monitor", {})
    return [
        ok(
            "pre_registered_test_set",
            bool(test_set.get("pre_registered")) and int(test_set.get("n", 0)) >= 200,
            f"pre_registered={test_set.get('pre_registered')}, n={test_set.get('n')}",
            "scan/evaluation.json#test_set",
        ),
        ok(
            "adversarial_tests_recorded",
            int(adversarial.get("cases", 0)) >= 10 and bool(adversarial.get("results_recorded")),
            f"cases={adversarial.get('cases')}, results_recorded={adversarial.get('results_recorded')}",
            "scan/evaluation.json#adversarial",
        ),
        ok(
            "drift_monitor_configured",
            bool(drift.get("enabled")) and len(drift.get("features", []) or []) >= 2,
            f"enabled={drift.get('enabled')}, features={drift.get('features')}",
            "scan/evaluation.json#drift_monitor",
        ),
        ok(
            "override_rate_telemetry",
            bool(evaluation.get("override_rate_telemetry", {}).get("enabled")),
            f"override_rate_telemetry={evaluation.get('override_rate_telemetry')}",
            "scan/evaluation.json#override_rate_telemetry",
        ),
        ok(
            "threshold_breach_alerts",
            bool(evaluation.get("threshold_alerts", {}).get("enabled")),
            f"threshold_alerts={evaluation.get('threshold_alerts')}",
            "scan/evaluation.json#threshold_alerts",
        ),
    ]


@checker("CH-FIN-009")
def check_fin009(bundle: Bundle) -> list[CriterionResult]:
    data = bundle.scan("security")
    pentest = data.get("pentest", {})
    remediation = data.get("remediation", {})
    as_of = date.fromisoformat(str(bundle.scope.get("as_of")))
    try:
        age_days = (as_of - date.fromisoformat(str(pentest.get("date")))).days
    except ValueError:
        age_days = 10_000
    return [
        ok(
            "pentest_current_and_llm_scope",
            0 <= age_days <= 548
            and bool(pentest.get("llm_attack_surface"))
            and _non_empty(pentest.get("report")),
            f"date={pentest.get('date')}, age_days={age_days}, llm_attack_surface={pentest.get('llm_attack_surface')}, report={pentest.get('report')!r}",
            "scan/security.json#pentest",
        ),
        ok(
            "no_open_critical_or_high",
            int(pentest.get("critical_open", 1)) == 0 and int(pentest.get("high_open", 1)) == 0,
            f"critical_open={pentest.get('critical_open')}, high_open={pentest.get('high_open')}",
            "scan/security.json#pentest",
        ),
        ok(
            "remediation_tracked_with_sla",
            bool(remediation.get("tracked")) and int(remediation.get("sla_days", 999)) <= 90,
            f"tracked={remediation.get('tracked')}, sla_days={remediation.get('sla_days')}",
            "scan/security.json#remediation",
        ),
    ]


@checker("CH-FIN-016", requires_docs=("docs/governance-charter.md",))
def check_fin016(bundle: Bundle) -> list[CriterionResult]:
    data = bundle.scan("agentic")
    tools = data.get("tools", []) or []
    gated = all(
        (not t.get("enabled", True))
        or t.get("side_effect") == "none"
        or bool(t.get("requires_approval"))
        for t in tools
    )
    audit = data.get("action_audit_trail", {})
    owner = str(data.get("named_owner", "")).strip()
    return [
        ok("named_owner", bool(owner), f"named_owner={owner!r}", "scan/agentic.json"),
        ok(
            "irreversible_actions_gated",
            bool(data.get("irreversible_action_gate")) and gated,
            f"irreversible_action_gate={data.get('irreversible_action_gate')}, all_side_effect_tools_gated={gated}",
            "scan/agentic.json#tools",
        ),
        ok(
            "action_audit_trail_chained",
            bool(audit.get("enabled")) and bool(audit.get("hash_chained")),
            f"action_audit_trail={audit}",
            "scan/agentic.json#action_audit_trail",
        ),
        ok(
            "limits_and_human_ownership_documented",
            bool(data.get("limits_documented")) and bool(data.get("human_ownership_statement")),
            f"limits_documented={data.get('limits_documented')}, human_ownership_statement={data.get('human_ownership_statement')}",
            "scan/agentic.json",
        ),
    ]
