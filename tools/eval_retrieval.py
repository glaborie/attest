#!/usr/bin/env python3
"""Measure retrieval on the golden obligation questions.

uv run python tools/eval_retrieval.py [--k 5] [--json]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from attest.retrieval import RuleRetriever, evaluate_retrieval

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    questions = [
        json.loads(line)
        for line in (ROOT / "golden" / "obligation_questions.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    retriever = RuleRetriever(ROOT / "rules")
    try:
        metrics = evaluate_retrieval(retriever, questions, k=args.k)
    finally:
        retriever.close()
    if args.json:
        print(json.dumps(metrics, indent=2))
    else:
        print(f"n={metrics['n']} k={metrics['k']}")
        print(f"recall_at_{args.k}={metrics['recall_at_k']:.4f}")
        print(f"top1_accuracy={metrics['top1_accuracy']:.4f}")
        print(f"mrr={metrics['mrr']:.4f}")
        print(f"misses={metrics['misses']}")
    return 0 if metrics["recall_at_k"] >= 0.95 else 1


if __name__ == "__main__":
    raise SystemExit(main())
