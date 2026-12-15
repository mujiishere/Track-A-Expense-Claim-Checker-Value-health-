from __future__ import annotations

import re
from typing import Iterable

from src.models import PolicyRule


DEFAULT_POLICY_RULES: list[PolicyRule] = [
    PolicyRule(
        rule_id="G-1",
        category="general",
        rule_type="structured",
        title="Valid GSTIN Format",
        rule_text="Bills above 500 INR must contain a valid 15-character GSTIN matching standard Indian GST format.",
        params={"min_amount_requiring_gst": 500},
    ),
    PolicyRule(
        rule_id="G-2",
        category="general",
        rule_type="structured",
        title="Bill Within Travel Dates",
        rule_text="Bill date must fall on or between travel_start_date and travel_end_date.",
        params={},
    ),
    PolicyRule(
        rule_id="G-3",
        category="general",
        rule_type="structured",
        title="Duplicate Bill Prevention",
        rule_text="Duplicate bills matching vendor, bill_number, bill_date, and amount are rejected.",
        params={},
    ),
    PolicyRule(
        rule_id="G-4",
        category="general",
        rule_type="structured",
        title="Arithmetic & Total Consistency",
        rule_text="Extracted line items must reconcile with the billed total within 2 INR tolerance.",
        params={"tolerance_inr": 2.0},
    ),
    PolicyRule(
        rule_id="G-5",
        category="general",
        rule_type="judgment",
        title="Business Purpose Alignment",
        rule_text="Expense must align with the stated trip_purpose; personal expenses are rejected.",
        params={},
    ),
    PolicyRule(
        rule_id="M-1",
        category="meal",
        rule_type="structured",
        title="Daily Meal Cap",
        rule_text="Total meal reimbursements per employee per day are capped at 800 INR across all bills.",
        params={"daily_cap_inr": 800.0},
    ),
    PolicyRule(
        rule_id="M-2",
        category="meal",
        rule_type="structured",
        title="No Alcohol Reimbursement",
        rule_text="Alcoholic beverages on meal bills are strictly prohibited and rejected in full.",
        params={},
    ),
    PolicyRule(
        rule_id="C-1",
        category="cab",
        rule_type="structured",
        title="Late-Night or Airport Cab Eligibility",
        rule_text="Cabs are reimbursed only for pickups at or after 21:00 (until 05:59) or for airport trips.",
        params={"min_hour": 21, "max_early_hour": 5},
    ),
    PolicyRule(
        rule_id="C-2",
        category="cab",
        rule_type="structured",
        title="Single Cab Ride Cap",
        rule_text="Cab rides exceeding 1500 INR require prior approval.",
        params={"prior_approval_threshold_inr": 1500.0},
    ),
    PolicyRule(
        rule_id="H-1",
        category="hotel",
        rule_type="structured",
        title="Nightly Hotel Cap & Prior Approval",
        rule_text="Hotel stays above 4000 INR per night require prior manager approval.",
        params={"nightly_approval_threshold_inr": 4000.0},
    ),
    PolicyRule(
        rule_id="H-2",
        category="hotel",
        rule_type="structured",
        title="Maximum Hotel Cap",
        rule_text="Hotel stays exceeding 8000 INR per night are rejected under standard policy.",
        params={"nightly_hard_cap_inr": 8000.0},
    ),
    PolicyRule(
        rule_id="H-3",
        category="hotel",
        rule_type="structured",
        title="Maximum Hotel Nights",
        rule_text="A single hotel claim may cover at most 7 nights.",
        params={"nights_max": 7},
    ),
    PolicyRule(
        rule_id="T-1",
        category="train",
        rule_type="structured",
        title="Train Fare Cap & Prior Approval",
        rule_text="Train tickets exceeding 3500 INR require prior manager approval.",
        params={"approval_threshold_inr": 3500.0},
    ),
    PolicyRule(
        rule_id="T-2",
        category="train",
        rule_type="judgment",
        title="Tatkal / Cancellation Charges",
        rule_text="Tatkal charges are allowed only for urgent business travel; voluntary cancellation fees are rejected.",
        params={},
    ),
    PolicyRule(
        rule_id="T-3",
        category="train",
        rule_type="structured",
        title="Maximum Train Fare Cap",
        rule_text="Train tickets exceeding 5000 INR per journey are rejected under standard policy.",
        params={"per_claim_cap_inr": 5000.0},
    ),
]


def retrieve_rules_in_memory(
    query_text: str,
    category: str | None,
    rules: Iterable[PolicyRule] = DEFAULT_POLICY_RULES,
    top_k: int = 5,
) -> list[PolicyRule]:
    """
    Category-filtered lexical ranking mirror of PostgreSQL FTS retrieval.
    Used when running unit tests or offline without a live PostgreSQL instance.
    """
    tokens = set(re.findall(r"[a-z0-9]+", query_text.lower()))
    candidates = [
        r for r in rules if r.active and (category is None or r.category in (category, "general"))
    ]

    def score(rule: PolicyRule) -> tuple[int, int, str]:
        hay = set(re.findall(r"[a-z0-9]+", f"{rule.title} {rule.rule_text}".lower()))
        overlap = len(tokens & hay)
        cat_boost = 1 if (category and rule.category == category) else 0
        return (cat_boost, overlap, rule.rule_id)

    ranked = sorted(candidates, key=score, reverse=True)
    return ranked[:top_k]
