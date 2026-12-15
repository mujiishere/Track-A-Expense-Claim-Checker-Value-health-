from datetime import date

from src.models import BillExtraction, ClaimRequest, RuleFinding
from src.rule_engine import aggregate_findings, evaluate_structured_rules


def _base_claim() -> ClaimRequest:
    return ClaimRequest(
        claim_id="CLM-T1",
        bill_id="BILL-T1",
        employee_id="EMP-001",
        grade="L2",
        trip_purpose="Client meeting",
        travel_start_date=date(2026, 2, 1),
        travel_end_date=date(2026, 2, 3),
        bill_text="placeholder",
    )


def test_precedence_missing_critical_beats_hard_violation():
    # Missing critical field -> needs_more_info even if other violations exist
    findings = [
        RuleFinding(rule_id="M-1", outcome="reject", category_tag="hard_violation", reason="Over cap"),
        RuleFinding(rule_id="G-4", outcome="needs_more_info", category_tag="missing_critical", reason="Missing vendor"),
    ]
    dec, rule_id, _, _ = aggregate_findings(findings)
    assert dec == "needs_more_info"
    assert rule_id == "G-4"


def test_precedence_duplicate_beats_hard_violation_and_missing_approval():
    findings = [
        RuleFinding(rule_id="H-1", outcome="needs_more_info", category_tag="approval_or_evidence_missing", reason="No approval"),
        RuleFinding(rule_id="M-1", outcome="reject", category_tag="hard_violation", reason="Over cap"),
        RuleFinding(rule_id="G-3", outcome="reject", category_tag="duplicate", reason="Duplicate"),
    ]
    dec, rule_id, _, _ = aggregate_findings(findings)
    assert dec == "reject"
    assert rule_id == "G-3"


def test_precedence_hard_violation_beats_missing_approval_or_gst():
    # Fix from Additions plan: a clearly rejectable bill with one missing minor field (e.g. GST) must REJECT, not NEEDS MORE INFO
    claim = _base_claim()
    ext = BillExtraction(
        vendor="Brewsky",
        bill_number="B-99",
        bill_date=date(2026, 2, 2),
        amount=900.0,
        category="meal",
        gst_number=None,  # minor missing evidence (>500 INR)
        has_alcohol=True,  # hard violation M-2
    )
    findings = evaluate_structured_rules(claim, ext)
    dec, rule_id, _, _ = aggregate_findings(findings)
    assert dec == "reject"
    assert rule_id in ("M-2", "M-1")


def test_precedence_approval_missing_returns_needs_more_info():
    claim = _base_claim()
    ext = BillExtraction(
        vendor="Taj",
        bill_number="H-10",
        bill_date=date(2026, 2, 2),
        amount=4500.0,
        category="hotel",
        gst_number="29ABCDE1234F1Z5",
        nights=1,
    )
    findings = evaluate_structured_rules(claim, ext)
    dec, rule_id, _, _ = aggregate_findings(findings)
    assert dec == "needs_more_info"
    assert rule_id == "H-1"
