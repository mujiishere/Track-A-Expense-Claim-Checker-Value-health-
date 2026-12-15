"""Evaluate B0 (majority), B1 (LLM-only), B2 (RAG+LLM), and Ours (Hybrid) with cached reproducibility."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.llm_client import LLMClient, LLMCache, regex_extract_bill
from src.models import ClaimRequest, PolicyRule
from src.pdf_extractor import extract_text_from_pdf
from src.rag import DEFAULT_POLICY_RULES, retrieve_rules_in_memory
from src.rule_engine import aggregate_findings, evaluate_structured_rules


def majority_label(labels: list[str]) -> str:
    """Deterministic majority-class baseline (tie-broken lexicographically)."""
    counts = Counter(labels)
    if not counts:
        raise ValueError("cannot compute baseline from an empty set")
    return sorted(counts, key=lambda label: (-counts[label], label))[0]


def _load_bill_text(item: dict) -> str:
    pdf_rel = item.get("pdf_path")
    if pdf_rel:
        pdf_abs = ROOT / pdf_rel
        if pdf_abs.exists():
            extracted = extract_text_from_pdf(pdf_abs)
            if extracted.strip():
                return extracted
    return item.get("bill_text", "")


def _llm_decide_baseline(
    llm: LLMClient,
    cache: LLMCache,
    prefix: str,
    item: dict,
    policy_context: str,
    bill_text: str,
    run_live: bool,
) -> tuple[str, str | None]:
    payload_str = json.dumps(
        {
            "prefix": prefix,
            "claim_id": item["claim_id"],
            "trip_purpose": item["trip_purpose"],
            "travel_start_date": item["travel_start_date"],
            "travel_end_date": item["travel_end_date"],
            "prior_approval_id": item.get("prior_approval_id"),
            "bill_text": bill_text,
            "policy_context": policy_context,
        },
        sort_keys=True,
    )
    key = f"{prefix}:{hashlib.sha256(payload_str.encode('utf-8')).hexdigest()[:24]}"
    cached = cache.get(key)
    if cached:
        return cached["decision"], cached.get("rule_id")

    if not run_live:
        return "approve", None

    prompt = (
        "You are an expense claim reviewer. Decide ONLY based on the policy below.\n"
        "Return strict JSON: {\"decision\": \"approve\"|\"reject\"|\"needs_more_info\", \"rule_id\": str|null}.\n\n"
        f"Policy:\n{policy_context}\n\n"
        f"Claim: employee={item['employee_id']}, purpose={item['trip_purpose']}, "
        f"travel={item['travel_start_date']}..{item['travel_end_date']}, "
        f"prior_approval={item.get('prior_approval_id')}\n"
        f"Bill:\n{bill_text}"
    )
    try:
        raw, _ = llm._call_chain(prompt, json_mode=True)
        parsed = json.loads(raw)
        dec = parsed.get("decision", "needs_more_info")
        if dec not in ("approve", "reject", "needs_more_info"):
            dec = "needs_more_info"
        rule_id = parsed.get("rule_id")
        cache.set(key, {"decision": dec, "rule_id": rule_id})
        return dec, rule_id
    except Exception:
        return "needs_more_info", None


def evaluate_dataset(
    path: Path,
    output_predictions: Path | None = None,
    run_live_llm: bool = False,
    llm_limit: int | None = None,
) -> dict:
    claims = json.loads(path.read_text(encoding="utf-8"))
    policy_full = (ROOT / "policy" / "reimbursement_policy.md").read_text(encoding="utf-8")
    llm = LLMClient()
    cache = llm.cache

    gold_decisions = [c["expected_decision"] for c in claims]
    maj_label = majority_label(gold_decisions)
    b0_correct = sum(1 for g in gold_decisions if g == maj_label)

    b1_correct = 0
    b2_correct = 0
    b1_b2_evaluated = 0

    ours_correct = 0
    rule_correct = 0
    rule_total = 0
    recall_hits = 0
    recall_total = 0

    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    per_cat: dict[str, list[int]] = defaultdict(list)
    failures: list[dict] = []
    predictions: list[dict] = []

    live_candidates = {
        c["claim_id"]
        for c in (
            [x for x in claims if str(x["claim_id"]).startswith("CLM-HARD")]
            + [x for x in claims if x.get("hand_reviewed") and not str(x["claim_id"]).startswith("CLM-HARD")]
            + [x for x in claims if not x.get("hand_reviewed")]
        )[:llm_limit]
    } if (run_live_llm and llm_limit is not None) else None

    for idx_claim, item in enumerate(claims):
        use_live_this = run_live_llm and (live_candidates is None or item["claim_id"] in live_candidates)
        bill_text = _load_bill_text(item)
        req = ClaimRequest(
            claim_id=item["claim_id"],
            bill_id=item["bill_id"],
            employee_id=item["employee_id"],
            grade=item.get("grade", "L2"),
            trip_purpose=item["trip_purpose"],
            travel_start_date=item["travel_start_date"],
            travel_end_date=item["travel_end_date"],
            prior_approval_id=item.get("prior_approval_id"),
            bill_text=bill_text,
        )

        # Ours: LLM extract (cached / live if enabled / regex fallback)
        if use_live_this:
            extraction, ext_src = llm.extract_bill(bill_text)
        else:
            # Check cache first; otherwise deterministic regex
            ext_key = f"extract:{hashlib.sha256(bill_text.encode('utf-8')).hexdigest()[:24]}"
            cached_ext = cache.get(ext_key)
            if cached_ext:
                from src.models import BillExtraction
                extraction = BillExtraction.model_validate(cached_ext)
                ext_src = "cache"
            else:
                extraction = regex_extract_bill(bill_text)
                ext_src = "regex_fallback"

        retrieved: list[PolicyRule] = retrieve_rules_in_memory(
            f"{extraction.category or ''} {req.trip_purpose} {bill_text}",
            extraction.category,
            DEFAULT_POLICY_RULES,
            top_k=5,
        )
        retrieved_ids = [r.rule_id for r in retrieved]

        findings = evaluate_structured_rules(req, extraction)

        # Evaluate judgment rules if any retrieved
        j_dec, j_rule, j_reason = "approve", None, None
        judgment_rules = [r for r in retrieved if r.rule_type == "judgment"]
        if judgment_rules:
            jr = judgment_rules[0]
            notes_raw = f"{extraction.notes or ''} {bill_text}".lower()
            if use_live_this:
                j_dec, j_reason = llm.evaluate_judgment_rule(jr, req.trip_purpose, extraction)
            elif any(w in notes_raw for w in ("personal", "family birthday", "vacation")):
                j_dec = "reject"
                j_reason = f"Rejected under {jr.rule_id}: personal expense detected."
            j_rule = jr.rule_id

        decision, rule_id, reason, _ = aggregate_findings(
            findings,
            judgment_decision=j_dec,  # type: ignore[arg-type]
            judgment_rule_id=j_rule,
            judgment_reason=j_reason,
        )

        gold_dec = item["expected_decision"]
        gold_rule = item.get("expected_rule")
        is_hit = int(decision == gold_dec)
        ours_correct += is_hit
        confusion[gold_dec][decision] += 1
        per_cat[item["category"]].append(is_hit)

        if gold_rule is not None:
            rule_total += 1
            if rule_id == gold_rule:
                rule_correct += 1
            recall_total += 1
            if gold_rule in retrieved_ids:
                recall_hits += 1

        # B1 & B2 (from cache or live LLM when --run-llm is passed)
        b1_dec, b1_rule = _llm_decide_baseline(llm, cache, "b1", item, policy_full, bill_text, use_live_this)
        rag_ctx = "\n".join(f"- {r.rule_id}: {r.rule_text}" for r in retrieved)
        b2_dec, b2_rule = _llm_decide_baseline(llm, cache, "b2", item, rag_ctx, bill_text, use_live_this)

        b1_key = f"b1:{hashlib.sha256(json.dumps({'prefix': 'b1', 'claim_id': item['claim_id'], 'trip_purpose': item['trip_purpose'], 'travel_start_date': item['travel_start_date'], 'travel_end_date': item['travel_end_date'], 'prior_approval_id': item.get('prior_approval_id'), 'bill_text': bill_text, 'policy_context': policy_full}, sort_keys=True).encode('utf-8')).hexdigest()[:24]}"
        b1_b2_was_run = bool(use_live_this or cache.get(b1_key))
        if b1_b2_was_run:
            b1_b2_evaluated += 1
            b1_correct += int(b1_dec == gold_dec)
            b2_correct += int(b2_dec == gold_dec)

        if not is_hit or (b1_b2_was_run and (b1_dec != gold_dec or b2_dec != gold_dec)):
            failures.append(
                {
                    "claim_id": item["claim_id"],
                    "category": item["category"],
                    "gold": {"decision": gold_dec, "rule": gold_rule},
                    "ours": {"decision": decision, "rule": rule_id, "extractor": ext_src},
                    "b1": {"decision": b1_dec, "rule": b1_rule} if b1_b2_was_run else None,
                    "b2": {"decision": b2_dec, "rule": b2_rule} if b1_b2_was_run else None,
                    "notes": item.get("notes", ""),
                }
            )

        predictions.append(
            {
                "claim_id": item["claim_id"],
                "decision": decision,
                "rule_id": rule_id,
                "reason": reason,
                "retrieved_rule_ids": retrieved_ids,
            }
        )

    if output_predictions is not None:
        output_predictions.parent.mkdir(parents=True, exist_ok=True)
        output_predictions.write_text(json.dumps(predictions, indent=2), encoding="utf-8")

    metrics = {
        "dataset": path.name,
        "total": len(claims),
        "b0_majority_accuracy": round(b0_correct / len(claims), 4),
        "b1_llm_only_accuracy": round(b1_correct / b1_b2_evaluated, 4) if b1_b2_evaluated else None,
        "b2_rag_llm_accuracy": round(b2_correct / b1_b2_evaluated, 4) if b1_b2_evaluated else None,
        "ours_hybrid_accuracy": round(ours_correct / len(claims), 4),
        "rule_citation_accuracy": round(rule_correct / max(1, rule_total), 4),
        "rag_recall_at_5": round(recall_hits / max(1, recall_total), 4),
        "per_category_accuracy": {k: round(sum(v) / len(v), 4) for k, v in per_cat.items()},
        "confusion_matrix": {k: dict(v) for k, v in confusion.items()},
        "sample_failures_and_disagreements": failures[:12],
    }
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "sealed_test"], default="dev")
    parser.add_argument("--save-predictions", action="store_true")
    parser.add_argument("--run-llm", action="store_true", help="Call live LLM APIs for extraction, B1, and B2 (and cache outputs)")
    parser.add_argument("--llm-limit", type=int, default=None, help="Optional max claims for live LLM calls")
    args = parser.parse_args()

    split_path = ROOT / "data" / "processed" / f"{args.split}.json"
    if not split_path.exists():
        raise FileNotFoundError(f"Run scripts/generate_data.py and scripts/split_data.py first: {split_path}")

    out_path = ROOT / "predictions.json" if args.save_predictions else None
    metrics = evaluate_dataset(
        split_path,
        output_predictions=out_path,
        run_live_llm=args.run_llm,
        llm_limit=args.llm_limit,
    )
    if args.split == "dev":
        (ROOT / "docs" / "eval_results.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
