from __future__ import annotations

from datetime import date, time
from typing import Any, Literal
from pydantic import BaseModel, Field

Category = Literal["meal", "cab", "hotel", "train"]
DecisionType = Literal["approve", "reject", "needs_more_info"]
RuleType = Literal["structured", "judgment"]


class LineItem(BaseModel):
    description: str
    amount: float = Field(ge=0)


class BillExtraction(BaseModel):
    """Structured fields extracted from raw bill text or PDF."""

    vendor: str | None = None
    bill_number: str | None = None
    bill_date: date | None = None
    bill_time: time | None = None
    amount: float | None = Field(default=None, ge=0)
    category: Category | None = None
    gst_number: str | None = None
    items: list[LineItem] = Field(default_factory=list)
    notes: str | None = None
    nights: int | None = Field(default=None, ge=1)
    is_airport_trip: bool = False
    has_alcohol: bool = False


class ClaimRequest(BaseModel):
    """Input payload for POST /decide."""

    claim_id: str = Field(min_length=1, max_length=64)
    bill_id: str = Field(min_length=1, max_length=64)
    employee_id: str = Field(min_length=1, max_length=32)
    grade: str = Field(default="L2", pattern=r"^(L1|L2|L3|L4|M1|M2)$")
    trip_purpose: str = Field(min_length=2)
    travel_start_date: date
    travel_end_date: date
    prior_approval_id: str | None = None
    bill_text: str | None = None
    extracted_override: BillExtraction | None = None


class PolicyRule(BaseModel):
    rule_id: str
    category: str
    rule_type: RuleType
    title: str
    rule_text: str
    params: dict[str, Any] = Field(default_factory=dict)
    active: bool = True


class RuleFinding(BaseModel):
    rule_id: str
    outcome: DecisionType
    category_tag: Literal[
        "missing_critical",
        "duplicate",
        "hard_violation",
        "approval_or_evidence_missing",
        "pass",
    ]
    reason: str
    evidence: dict[str, Any] = Field(default_factory=dict)


class DecisionResponse(BaseModel):
    claim_id: str
    bill_id: str
    decision: DecisionType
    primary_rule_id: str | None = None
    reason: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    retrieved_rule_ids: list[str] = Field(default_factory=list)
    extracted: BillExtraction | None = None
    guardrail_notes: list[str] = Field(default_factory=list)
    model_version: str
