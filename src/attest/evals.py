"""Evaluation runner for the evidence engine, golden questions and narrative.

`build_report()` runs offline with the deterministic stub narrator and returns a report with
verdict accuracy (base expectations plus every mutation row), retrieval recall@5 on the golden
questions, citation precision and hallucinated-citation count on the rendered narrative,
abstention accuracy on obligations whose evidence is missing, p50 latency per pack and the
narrative cost (0 USD for the stub). `check_gate()` enforces the three hard gates: no
hallucinated citations, verdict accuracy of 1.0 and retrieval recall@5 at or above 0.95.
"""

from __future__ import annotations

import argparse
import json
import shutil
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml

from .citations import find_citations, split_claims, validate_claims
from .evaluate import evaluate
from .evidence import Bundle
from .models import Pack, Status
from .narrator import StubNarrator
from .retrieval import RuleRetriever, evaluate_retrieval

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_METRICS = (
    "verdict_accuracy",
    "retrieval_recall_at_5",
    "citation_precision",
    "hallucinated_citations",
    "abstention_accuracy",
    "p50_latency_ms",
    "cost_usd_per_pack",
)


def load_golden(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def load_mutations(path: Path) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    mutations: list[dict[str, Any]] = list(data.get("mutations", []) or [])
    return mutations


def apply_mutation(root: Path, mutation: dict[str, Any]) -> None:
    if "set" in mutation:
        spec = mutation["set"]
        path = root / spec["file"]
        data = json.loads(path.read_text(encoding="utf-8"))
        parts = spec["path"].split(".")
        cursor: Any = data
        for part in parts[:-1]:
            cursor = cursor[part]
        cursor[parts[-1]] = spec["value"]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    elif "append" in mutation:
        spec = mutation["append"]
        path = root / spec["file"]
        path.write_text(path.read_text(encoding="utf-8") + spec["text"], encoding="utf-8")
    elif "delete" in mutation:
        (root / mutation["delete"]).unlink()
    else:
        raise ValueError(f"unknown mutation operation: {mutation}")


def evaluate_verdicts(
    scenario_dir: Path,
    rules_dir: Path,
    base_expected: dict[str, str],
    mutations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare derived statuses with base expectations and every mutation expectation."""
    correct = 0
    cases = 0
    misses: list[dict[str, str | None]] = []

    bundle = Bundle.load(scenario_dir)
    pack = evaluate(bundle, rules_dir)
    actual = {finding.rule_id: finding.status.value for finding in pack.findings}
    for rule_id, expected in base_expected.items():
        cases += 1
        observed = actual.get(rule_id)
        if observed == expected:
            correct += 1
        else:
            misses.append(
                {"scope": "base", "rule_id": rule_id, "expected": expected, "actual": observed}
            )

    with tempfile.TemporaryDirectory() as tmp:
        for mutation in mutations:
            dest = Path(tmp) / str(mutation["name"])
            shutil.copytree(scenario_dir, dest)
            apply_mutation(dest, mutation)
            mutated_pack = evaluate(Bundle.load(dest), rules_dir)
            rule_id = str(mutation["rule_id"])
            observed = next(
                (f.status.value for f in mutated_pack.findings if f.rule_id == rule_id), None
            )
            expected = str(mutation["expect"])
            cases += 1
            if observed == expected:
                correct += 1
            else:
                misses.append(
                    {
                        "scope": f"mutation:{mutation['name']}",
                        "rule_id": rule_id,
                        "expected": expected,
                        "actual": observed,
                    }
                )
    return {
        "cases": cases,
        "correct": correct,
        "accuracy": correct / cases if cases else 0.0,
        "misses": misses,
    }


def evaluate_citations(narrative: str, pack: Pack, bundle: Bundle) -> dict[str, Any]:
    """Measure citation precision and the hallucinated-citation count on rendered narrative."""
    report = validate_claims(narrative, pack, bundle)
    total = len(find_citations(narrative))
    valid = sum(len(find_citations(claim)) for claim in report.kept_claims)
    hallucinated = len(report.hallucinated_rule_ids) + len(report.unknown_evidence_paths)
    return {
        "citation_count": total,
        "valid_citations": valid,
        "citation_precision": valid / total if total else 0.0,
        "hallucinated_citations": hallucinated,
        "dropped_claims": len(report.dropped_claims),
        "uncited_claims": report.uncited_claims,
    }


def evaluate_abstention(narrative: str, pack: Pack) -> dict[str, Any]:
    """Check that each missing-evidence obligation is stated as missing without a cited path."""
    claims = split_claims(narrative)
    missing = [finding for finding in pack.findings if finding.status is Status.MISSING]
    correct = 0
    misses: list[str] = []
    for finding in missing:
        related = [
            claim
            for claim in claims
            if finding.rule_id in {c.rule_id for c in find_citations(claim)}
        ]
        has_missing_wording = any("missing" in claim.lower() for claim in related)
        cited_evidence = [
            citation
            for claim in related
            for citation in find_citations(claim)
            if citation.evidence_path
        ]
        if related and has_missing_wording and not cited_evidence:
            correct += 1
        else:
            misses.append(finding.rule_id)
    return {
        "cases": len(missing),
        "correct": correct,
        "accuracy": correct / len(missing) if missing else 1.0,
        "misses": misses,
    }


def check_gate(metrics: dict[str, Any], thresholds: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    for key in REQUIRED_METRICS:
        if key not in metrics:
            failures.append(f"missing metric: {key}")
    if failures:
        return failures
    if int(metrics["hallucinated_citations"]) > int(thresholds["hallucinated_citations_max"]):
        failures.append(
            "hallucinated_citations "
            f"{metrics['hallucinated_citations']} > {thresholds['hallucinated_citations_max']}"
        )
    if float(metrics["verdict_accuracy"]) < float(thresholds["verdict_accuracy_min"]):
        failures.append(
            f"verdict_accuracy {metrics['verdict_accuracy']} < {thresholds['verdict_accuracy_min']}"
        )
    if float(metrics["retrieval_recall_at_5"]) < float(thresholds["retrieval_recall_at_5_min"]):
        failures.append(
            "retrieval_recall_at_5 "
            f"{metrics['retrieval_recall_at_5']} < {thresholds['retrieval_recall_at_5_min']}"
        )
    return failures


def build_report(
    *,
    scenario_dir: Path | None = None,
    rules_dir: Path | None = None,
    golden_path: Path | None = None,
    questions_path: Path | None = None,
    mutations_path: Path | None = None,
    runs: int = 5,
) -> dict[str, Any]:
    """Run all offline evaluations and return the report object."""
    scenario = scenario_dir or ROOT / "scenarios" / "demo-bank-cv-screening"
    rules = rules_dir or ROOT / "rules"
    golden_file = golden_path or ROOT / "evaluation" / "golden.json"
    questions_file = questions_path or ROOT / "golden" / "obligation_questions.jsonl"
    mutations_file = mutations_path or ROOT / "golden" / "mutations.yaml"

    golden = load_golden(golden_file)
    thresholds: dict[str, Any] = dict(golden["thresholds"])
    mutations = load_mutations(mutations_file)
    base_expected: dict[str, str] = dict(golden["base_expected_statuses"])

    verdicts = evaluate_verdicts(scenario, rules, base_expected, mutations)

    retriever = RuleRetriever(rules)
    try:
        retrieval = evaluate_retrieval(retriever, load_jsonl(questions_file), k=5)
    finally:
        retriever.close()

    base_bundle = Bundle.load(scenario)
    base_pack = evaluate(base_bundle, rules)
    narrative = StubNarrator().generate(base_pack, base_bundle)
    citations = evaluate_citations(narrative.text, base_pack, base_bundle)
    abstention = evaluate_abstention(narrative.text, base_pack)

    latencies_ms: list[float] = []
    for _ in range(max(1, runs)):
        start = time.perf_counter()
        bundle = Bundle.load(scenario)
        pack = evaluate(bundle, rules)
        StubNarrator().generate(pack, bundle)
        latencies_ms.append((time.perf_counter() - start) * 1000.0)

    metrics: dict[str, Any] = {
        "verdict_accuracy": verdicts["accuracy"],
        "verdict_cases": verdicts["cases"],
        "verdict_correct": verdicts["correct"],
        "retrieval_recall_at_5": retrieval["recall_at_k"],
        "retrieval_cases": retrieval["n"],
        "citation_precision": citations["citation_precision"],
        "citation_count": citations["citation_count"],
        "hallucinated_citations": citations["hallucinated_citations"],
        "abstention_accuracy": abstention["accuracy"],
        "abstention_cases": abstention["cases"],
        "p50_latency_ms": round(statistics.median(latencies_ms), 3),
        "cost_usd_per_pack": round(narrative.usage.cost_usd, 6),
        "narrative_tokens": narrative.usage.total_tokens,
    }
    failures = check_gate(metrics, thresholds)
    return {
        "schema_version": "0.1",
        "pack_id": base_pack.pack_id,
        "content_digest": base_pack.content_digest,
        "metrics": metrics,
        "thresholds": thresholds,
        "gate": {"passed": not failures, "failures": failures},
        "details": {
            "verdict_misses": verdicts["misses"],
            "retrieval_misses": retrieval["misses"],
            "abstention_misses": abstention["misses"],
            "dropped_claims": citations["dropped_claims"],
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Attest offline evaluation runner")
    parser.add_argument("--out", default=None, help="write the report JSON to this path")
    parser.add_argument("--runs", type=int, default=5, help="timing repetitions for p50 latency")
    parser.add_argument("--check", action="store_true", help="exit non-zero when a gate fails")
    parser.add_argument("--golden", default=None, help="golden expectations JSON path")
    args = parser.parse_args(argv)

    report = build_report(
        golden_path=Path(args.golden) if args.golden else None,
        runs=args.runs,
    )
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    metrics = report["metrics"]
    print(f"pack_id={report['pack_id']}")
    print(
        f"verdict_accuracy={metrics['verdict_accuracy']:.4f} ({metrics['verdict_correct']}/{metrics['verdict_cases']})"
    )
    print(
        f"retrieval_recall_at_5={metrics['retrieval_recall_at_5']:.4f} (n={metrics['retrieval_cases']})"
    )
    print(
        f"citation_precision={metrics['citation_precision']:.4f} citations={metrics['citation_count']}"
    )
    print(f"hallucinated_citations={metrics['hallucinated_citations']}")
    print(
        f"abstention_accuracy={metrics['abstention_accuracy']:.4f} (n={metrics['abstention_cases']})"
    )
    print(f"p50_latency_ms={metrics['p50_latency_ms']}")
    print(f"cost_usd_per_pack={metrics['cost_usd_per_pack']} tokens={metrics['narrative_tokens']}")
    print(f"gate_passed={report['gate']['passed']} failures={report['gate']['failures']}")
    if args.check and not report["gate"]["passed"]:
        return 1
    return 0 if report["gate"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
