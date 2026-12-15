"""Evaluate B0 (majority class) and Hybrid rule-engine pipeline on dev (and sealed test when requested)."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.llm_client import regex_extract_bill
from src.models import ClaimRequest
from src.rag import DEFAULT_POLICY_RULES, retrieve_rules_in_memory
from src.rule_engine import aggregate_findings, evaluate_structured_rules


def majority_label(labels: list[str]) -> str:
    """Deterministic majority-class baseline (tie-broken lexicographically)."""
    counts = Counter(labels)
    if not counts:
        raise ValueError("cannot compute baseline from an empty set")
    return sorted(counts, key=lambda label: (-counts[label], label))[0]


def evaluate_dataset(path: Path, output_predictions: Path | None = None) -> dict:
    claims = json.loads(path.read_text(encoding="utf-8"))
    gold_decisions = [c["expected_decision"] for c in claims]
    maj_label = majority_label(gold_decisions)
    b0_correct = sum(1 for g in gold_decisions if g == maj_label)

    correct = 0
    rule_correct = 0
    rule_total = 0
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    per_cat: dict[str, list[int]] = defaultdict(list)
    predictions: list[dict] = []

    for item in claims:
        req = ClaimRequest(
            claim_id=item["claim_id"],
            bill_id=item["bill_id"],
            employee_id=item["employee_id"],
            grade=item.get("grade", "L2"),
            trip_purpose=item["trip_purpose"],
            travel_start_date=item["travel_start_date"],
            travel_end_date=item["travel_end_date"],
            prior_approval_id=item.get("prior_approval_id"),
            bill_text=item["bill_text"],
        )
        extraction = regex_extract_bill(req.bill_text or "")
        retrieved = retrieve_rules_in_memory(
            f"{extraction.category or ''} {req.trip_purpose} {req.bill_text or ''}",
            extraction.category,
            DEFAULT_POLICY_RULES,
            top_k=5,
        )
        findings = evaluate_structured_rules(req, extraction)
        decision, rule_id, reason, _ = aggregate_findings(findings)

        gold_dec = item["expected_decision"]
        gold_rule = item.get("expected_rule")
        is_hit = int(decision == gold_dec)
        correct += is_hit
        confusion[gold_dec][decision] += 1
        per_cat[item["category"]].append(is_hit)

        if gold_rule is not None:
            rule_total += 1
            if rule_id == gold_rule:
                rule_correct += 1

        predictions.append(
            {
                "claim_id": item["claim_id"],
                "decision": decision,
                "rule_id": rule_id,
                "reason": reason,
                "retrieved_rule_ids": [r.rule_id for r in retrieved],
            }
        )

    if output_predictions is not None:
        output_predictions.parent.mkdir(parents=True, exist_ok=True)
        output_predictions.write_text(json.dumps(predictions, indent=2), encoding="utf-8")

    return {
        "dataset": path.name,
        "total": len(claims),
        "b0_majority_accuracy": round(b0_correct / len(claims), 4),
        "hybrid_decision_accuracy": round(correct / len(claims), 4),
        "rule_citation_accuracy": round(rule_correct / max(1, rule_total), 4),
        "per_category_accuracy": {k: round(sum(v) / len(v), 4) for k, v in per_cat.items()},
        "confusion_matrix": {k: dict(v) for k, v in confusion.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "sealed_test"], default="dev")
    parser.add_argument("--save-predictions", action="store_true")
    args = parser.parse_args()

    split_path = ROOT / "data" / "processed" / f"{args.split}.json"
    if not split_path.exists():
        raise FileNotFoundError(f"Run scripts/generate_data.py and scripts/split_data.py first: {split_path}")

    out_path = ROOT / "predictions.json" if args.save_predictions else None
    metrics = evaluate_dataset(split_path, output_predictions=out_path)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
