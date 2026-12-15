"""Policy rules and deterministic claim evaluation.

The LLM may extract or explain a claim, but this module is the source of truth
for arithmetic, caps, time windows, approvals, and duplicate handling.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any


class Decision(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    NEEDS_MORE_INFO = "NEEDS MORE INFO"


@dataclass(frozen=True)
class RuleResult:
    decision: Decision
    rule_id: str
    evidence: dict[str, Any]


POLICY_RULES: tuple[dict[str, Any], ...] = (
    {"id": "M-1", "category": "meal", "type": "structured", "params": {"per_claim_cap": "800"}, "text": "A meal claim may not exceed ₹800 per claim."},
    {"id": "M-2", "category": "meal", "type": "structured", "params": {"daily_cap": "800"}, "text": "An employee may claim at most ₹800 in meals per day."},
    {"id": "M-3", "category": "meal", "type": "judgment", "params": {}, "text": "A meal must have a documented business purpose."},
    {"id": "M-4", "category": "meal", "type": "structured", "params": {"receipt_required_above": "200"}, "text": "A receipt is required for meals above ₹200."},
    {"id": "C-1", "category": "cab", "type": "structured", "params": {"per_claim_cap": "1500"}, "text": "A cab claim may not exceed ₹1,500 per trip."},
    {"id": "C-2", "category": "cab", "type": "structured", "params": {"late_night_start": "21:00", "approval_required": True}, "text": "Cab travel at or after 21:00 requires manager approval."},
    {"id": "C-3", "category": "cab", "type": "judgment", "params": {}, "text": "A cab must have a work-related destination and purpose."},
    {"id": "H-1", "category": "hotel", "type": "structured", "params": {"daily_cap": "4000"}, "text": "A hotel room may cost at most ₹4,000 per night."},
    {"id": "H-2", "category": "hotel", "type": "structured", "params": {"nights_max": 7}, "text": "A hotel claim may cover at most seven nights."},
    {"id": "H-3", "category": "hotel", "type": "judgment", "params": {}, "text": "A hotel stay must include a business purpose and destination."},
    {"id": "T-1", "category": "train", "type": "structured", "params": {"per_claim_cap": "5000"}, "text": "A train claim may not exceed ₹5,000 per journey."},
    {"id": "T-2", "category": "train", "type": "structured", "params": {"receipt_required": True}, "text": "A train claim requires a ticket or receipt."},
    {"id": "G-1", "category": "all", "type": "structured", "params": {"duplicate_block": True}, "text": "The same employee, vendor, date, amount and receipt cannot be claimed twice."},
    {"id": "G-2", "category": "all", "type": "structured", "params": {"currency": "INR"}, "text": "Claims must be submitted in INR."},
)


def _money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def evaluate_claim(claim: dict[str, Any], *, day_total: Decimal | None = None, duplicate: bool = False) -> RuleResult:
    """Evaluate one normalized claim using precedence: info, reject, approve."""
    missing = [field for field in ("employee_id", "vendor", "date", "amount", "category") if not claim.get(field)]
    if missing:
        return RuleResult(Decision.NEEDS_MORE_INFO, "DATA-1", {"missing_fields": missing})
    amount = _money(claim["amount"])
    category = str(claim["category"]).lower()
    if amount <= 0:
        return RuleResult(Decision.NEEDS_MORE_INFO, "DATA-2", {"amount": str(amount)})
    if duplicate:
        return RuleResult(Decision.REJECT, "G-1", {"duplicate": True})
    if category == "meal" and amount > Decimal("800"):
        return RuleResult(Decision.REJECT, "M-1", {"amount": str(amount), "cap": "800.00"})
    if category == "meal" and day_total is not None and _money(day_total) > Decimal("800"):
        return RuleResult(Decision.REJECT, "M-2", {"day_total": str(_money(day_total)), "cap": "800.00"})
    if category == "cab" and amount > Decimal("1500"):
        return RuleResult(Decision.REJECT, "C-1", {"amount": str(amount), "cap": "1500.00"})
    if category == "cab" and claim.get("time") and str(claim["time"]) >= "21:00" and not claim.get("manager_approved", False):
        return RuleResult(Decision.NEEDS_MORE_INFO, "C-2", {"time": claim["time"], "manager_approval": "required"})
    if category == "hotel" and amount > Decimal("4000"):
        return RuleResult(Decision.REJECT, "H-1", {"nightly_amount": str(amount), "cap": "4000.00"})
    if category == "hotel" and int(claim.get("nights", 1)) > 7:
        return RuleResult(Decision.REJECT, "H-2", {"nights": claim["nights"], "max_nights": 7})
    if category == "train" and amount > Decimal("5000"):
        return RuleResult(Decision.REJECT, "T-1", {"amount": str(amount), "cap": "5000.00"})
    return RuleResult(Decision.APPROVE, "APPROVED", {"amount": str(amount)})
