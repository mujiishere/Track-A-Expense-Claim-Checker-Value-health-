from __future__ import annotations

from datetime import time
from decimal import Decimal
from typing import Any

from src.models import (
    BillExtraction,
    ClaimRequest,
    DecisionType,
    PolicyRule,
    RuleFinding,
)
from src.validators import contains_alcohol, money, validate_extraction


def evaluate_structured_rules(
    claim: ClaimRequest,
    extraction: BillExtraction,
    daily_meal_total_existing: float = 0.0,
    is_duplicate: bool = False,
) -> list[RuleFinding]:
    """Evaluate all deterministic structured rules against extracted bill + claim context."""
    findings: list[RuleFinding] = []
    missing_critical, warnings = validate_extraction(extraction)

    if missing_critical:
        findings.append(
            RuleFinding(
                rule_id="G-4",
                outcome="needs_more_info",
                category_tag="missing_critical",
                reason=f"Missing critical bill fields: {', '.join(missing_critical)}.",
                evidence={"missing_fields": missing_critical},
            )
        )

    if is_duplicate:
        findings.append(
            RuleFinding(
                rule_id="G-3",
                outcome="reject",
                category_tag="duplicate",
                reason="Rejected under G-3: duplicate bill matching vendor, bill number, date, and amount.",
                evidence={
                    "vendor": extraction.vendor,
                    "bill_number": extraction.bill_number,
                    "bill_date": str(extraction.bill_date),
                    "amount": extraction.amount,
                },
            )
        )

    for w in warnings:
        if w.startswith("items_sum_mismatch"):
            findings.append(
                RuleFinding(
                    rule_id="G-4",
                    outcome="needs_more_info",
                    category_tag="approval_or_evidence_missing",
                    reason=f"Needs more info under G-4: {w}.",
                    evidence={"warning": w},
                )
            )
        elif w == "invalid_or_missing_gst":
            findings.append(
                RuleFinding(
                    rule_id="G-1",
                    outcome="needs_more_info",
                    category_tag="approval_or_evidence_missing",
                    reason="Needs more info under G-1: valid 15-character GSTIN required for bills above ₹500.",
                    evidence={"gst_number": extraction.gst_number, "amount": extraction.amount},
                )
            )

    if extraction.bill_date is not None:
        if not (claim.travel_start_date <= extraction.bill_date <= claim.travel_end_date):
            findings.append(
                RuleFinding(
                    rule_id="G-2",
                    outcome="reject",
                    category_tag="hard_violation",
                    reason=(
                        f"Rejected under G-2: bill date {extraction.bill_date} is outside "
                        f"travel window {claim.travel_start_date}..{claim.travel_end_date}."
                    ),
                    evidence={
                        "bill_date": str(extraction.bill_date),
                        "travel_start_date": str(claim.travel_start_date),
                        "travel_end_date": str(claim.travel_end_date),
                    },
                )
            )

    cat = extraction.category
    amount_dec = money(extraction.amount) if extraction.amount is not None else Decimal("0.00")
    amount = float(amount_dec)

    if cat == "meal":
        has_alc = extraction.has_alcohol or contains_alcohol(
            [i.description for i in extraction.items],
            notes=extraction.notes,
            raw_text=claim.bill_text,
        )
        if has_alc:
            findings.append(
                RuleFinding(
                    rule_id="M-2",
                    outcome="reject",
                    category_tag="hard_violation",
                    reason="Rejected under M-2: alcoholic beverages are not reimbursable.",
                    evidence={"has_alcohol": True},
                )
            )

        existing_dec = money(daily_meal_total_existing)
        projected_dec = existing_dec + amount_dec
        if projected_dec > Decimal("800.00"):
            findings.append(
                RuleFinding(
                    rule_id="M-1",
                    outcome="reject",
                    category_tag="hard_violation",
                    reason=(
                        f"Rejected under M-1: day meal total ₹{projected_dec:.2f} "
                        f"exceeds the ₹800.00 daily cap."
                    ),
                    evidence={
                        "existing_day_total": float(existing_dec),
                        "bill_amount": float(amount_dec),
                        "day_total": float(projected_dec),
                        "cap": 800.0,
                    },
                )
            )

    elif cat == "cab":
        t = extraction.bill_time
        is_late = t is not None and (t >= time(21, 0) or t < time(6, 0))
        if not is_late and not extraction.is_airport_trip:
            if t is None:
                findings.append(
                    RuleFinding(
                        rule_id="C-1",
                        outcome="needs_more_info",
                        category_tag="approval_or_evidence_missing",
                        reason="Needs more info under C-1: cab pickup time or airport trip confirmation is missing.",
                        evidence={"bill_time": None, "is_airport_trip": False},
                    )
                )
            else:
                findings.append(
                    RuleFinding(
                        rule_id="C-1",
                        outcome="reject",
                        category_tag="hard_violation",
                        reason=(
                            f"Rejected under C-1: cab at {t.strftime('%H:%M')} is neither "
                            "after 21:00 nor an airport trip."
                        ),
                        evidence={"bill_time": t.strftime("%H:%M"), "is_airport_trip": False},
                    )
                )
        if amount_dec > Decimal("1500.00") and not claim.prior_approval_id:
            findings.append(
                RuleFinding(
                    rule_id="C-2",
                    outcome="needs_more_info",
                    category_tag="approval_or_evidence_missing",
                    reason=f"Needs more info under C-2: cab fare ₹{amount_dec:.2f} exceeds ₹1,500 without prior approval.",
                    evidence={"amount": amount, "threshold": 1500.0, "prior_approval_id": None},
                )
            )

    elif cat == "hotel":
        nights = extraction.nights or max(1, (claim.travel_end_date - claim.travel_start_date).days or 1)
        if nights > 7:
            findings.append(
                RuleFinding(
                    rule_id="H-3",
                    outcome="reject",
                    category_tag="hard_violation",
                    reason=f"Rejected under H-3: hotel stay of {nights} nights exceeds maximum 7 nights.",
                    evidence={"nights": nights, "nights_max": 7},
                )
            )
        per_night_dec = (amount_dec / Decimal(nights)).quantize(Decimal("0.01"))
        per_night = float(per_night_dec)
        if per_night_dec > Decimal("8000.00"):
            findings.append(
                RuleFinding(
                    rule_id="H-2",
                    outcome="reject",
                    category_tag="hard_violation",
                    reason=f"Rejected under H-2: hotel rate ₹{per_night_dec:.2f}/night exceeds maximum cap ₹8,000/night.",
                    evidence={"per_night": per_night, "nights": nights, "hard_cap": 8000.0},
                )
            )
        elif per_night_dec > Decimal("4000.00") and not claim.prior_approval_id:
            findings.append(
                RuleFinding(
                    rule_id="H-1",
                    outcome="needs_more_info",
                    category_tag="approval_or_evidence_missing",
                    reason=(
                        f"Needs more info under H-1: hotel rate ₹{per_night_dec:.2f}/night exceeds ₹4,000/night "
                        "without prior approval."
                    ),
                    evidence={"per_night": per_night, "nights": nights, "threshold": 4000.0},
                )
            )

    elif cat == "train":
        if amount_dec > Decimal("5000.00"):
            findings.append(
                RuleFinding(
                    rule_id="T-3",
                    outcome="reject",
                    category_tag="hard_violation",
                    reason=f"Rejected under T-3: train fare ₹{amount_dec:.2f} exceeds maximum ₹5,000 cap.",
                    evidence={"amount": amount, "per_claim_cap": 5000.0},
                )
            )
        elif amount_dec > Decimal("3500.00") and not claim.prior_approval_id:
            findings.append(
                RuleFinding(
                    rule_id="T-1",
                    outcome="needs_more_info",
                    category_tag="approval_or_evidence_missing",
                    reason=f"Needs more info under T-1: train fare ₹{amount_dec:.2f} exceeds ₹3,500 without prior approval.",
                    evidence={"amount": amount, "threshold": 3500.0},
                )
            )

    return findings


def aggregate_findings(
    findings: list[RuleFinding],
    judgment_decision: DecisionType = "approve",
    judgment_rule_id: str | None = None,
    judgment_reason: str | None = None,
) -> tuple[DecisionType, str | None, str, dict[str, Any]]:
    """
    Exact decision precedence from Track A Additions to the Team Plan:
      1. Missing critical field -> needs_more_info
      2. Duplicate -> reject
      3. Hard violation -> reject (with rule ID)
      4. Approval or evidence missing -> needs_more_info
      5. Otherwise -> judgment outcome or approve
    """
    priority_order = [
        ("missing_critical", "needs_more_info"),
        ("duplicate", "reject"),
        ("hard_violation", "reject"),
        ("approval_or_evidence_missing", "needs_more_info"),
    ]

    for tag, outcome in priority_order:
        matched = [f for f in findings if f.category_tag == tag]
        if matched:
            primary = matched[0]
            return outcome, primary.rule_id, primary.reason, primary.evidence

    if judgment_decision != "approve":
        return (
            judgment_decision,
            judgment_rule_id or "G-5",
            judgment_reason or "Flagged by policy judgment rule.",
            {"judgment_rule": judgment_rule_id or "G-5"},
        )

    return "approve", None, "Approved: bill satisfies all applicable reimbursement rules.", {}


def apply_citation_guardrail(
    cited_rule_id: str | None,
    retrieved_rules: list[PolicyRule],
) -> tuple[str | None, list[str]]:
    """Discard any rule citation that was not present in the retrieved RAG rules."""
    notes: list[str] = []
    retrieved_ids = {r.rule_id for r in retrieved_rules}
    if cited_rule_id and cited_rule_id not in retrieved_ids:
        notes.append(f"Guardrail discarded uncited/unretrieved rule_id={cited_rule_id}")
        return None, notes
    return cited_rule_id, notes
