from datetime import date, time

from src.models import BillExtraction, ClaimRequest, PolicyRule
from src.rule_engine import (
    aggregate_findings,
    apply_citation_guardrail,
    evaluate_structured_rules,
)


def _claim(**kwargs) -> ClaimRequest:
    defaults = dict(
        claim_id="CLM-B1",
        bill_id="BILL-B1",
        employee_id="EMP-012",
        grade="L2",
        trip_purpose="Client visit",
        travel_start_date=date(2026, 2, 1),
        travel_end_date=date(2026, 2, 5),
        bill_text="raw",
    )
    defaults.update(kwargs)
    return ClaimRequest(**defaults)


def test_meal_boundary_799_vs_800_vs_801():
    for amt, expected in [(799.0, "approve"), (800.0, "approve"), (801.0, "reject")]:
        ext = BillExtraction(
            vendor="Udupi",
            bill_number=f"M-{int(amt)}",
            bill_date=date(2026, 2, 2),
            amount=amt,
            category="meal",
            gst_number="29ABCDE1234F1Z5",
        )
        dec, rule_id, _, _ = aggregate_findings(evaluate_structured_rules(_claim(), ext))
        assert dec == expected
        if expected == "reject":
            assert rule_id == "M-1"


def test_meal_cross_claim_daily_cap():
    ext = BillExtraction(
        vendor="Cafe",
        bill_number="M-500",
        bill_date=date(2026, 2, 2),
        amount=350.0,
        category="meal",
    )
    dec, rule_id, _, ev = aggregate_findings(
        evaluate_structured_rules(_claim(), ext, daily_meal_total_existing=500.0)
    )
    assert dec == "reject"
    assert rule_id == "M-1"
    assert ev["day_total"] == 850.0


def test_cab_boundary_2059_vs_2101_vs_airport():
    cab_early = BillExtraction(
        vendor="Uber", bill_number="C-1", bill_date=date(2026, 2, 2),
        bill_time=time(20, 59), amount=400.0, category="cab", is_airport_trip=False
    )
    assert aggregate_findings(evaluate_structured_rules(_claim(), cab_early))[0] == "reject"

    cab_late = BillExtraction(
        vendor="Uber", bill_number="C-2", bill_date=date(2026, 2, 2),
        bill_time=time(21, 1), amount=400.0, category="cab", is_airport_trip=False
    )
    assert aggregate_findings(evaluate_structured_rules(_claim(), cab_late))[0] == "approve"

    cab_airport = BillExtraction(
        vendor="Meru", bill_number="C-3", bill_date=date(2026, 2, 2),
        bill_time=time(14, 0), amount=400.0, category="cab", is_airport_trip=True
    )
    assert aggregate_findings(evaluate_structured_rules(_claim(), cab_airport))[0] == "approve"


def test_hotel_boundary_4000_vs_4001():
    h_ok = BillExtraction(
        vendor="Lemon Tree", bill_number="H-1", bill_date=date(2026, 2, 2),
        amount=4000.0, category="hotel", gst_number="29ABCDE1234F1Z5", nights=1
    )
    assert aggregate_findings(evaluate_structured_rules(_claim(), h_ok))[0] == "approve"

    h_needs = BillExtraction(
        vendor="Taj", bill_number="H-2", bill_date=date(2026, 2, 2),
        amount=4001.0, category="hotel", gst_number="29ABCDE1234F1Z5", nights=1
    )
    dec, rule_id, _, _ = aggregate_findings(evaluate_structured_rules(_claim(), h_needs))
    assert dec == "needs_more_info"
    assert rule_id == "H-1"

    h_approved = _claim(prior_approval_id="APR-777")
    assert aggregate_findings(evaluate_structured_rules(h_approved, h_needs))[0] == "approve"


def test_citation_guardrail_discards_unretrieved_rule():
    retrieved = [
        PolicyRule(rule_id="M-1", category="meal", rule_type="structured", title="Cap", rule_text="800")
    ]
    kept, notes = apply_citation_guardrail("X-99", retrieved)
    assert kept is None
    assert len(notes) == 1


def test_hotel_max_nights_and_train_hard_cap():
    h_long = BillExtraction(
        vendor="Lemon Tree", bill_number="H-8N", bill_date=date(2026, 2, 2),
        amount=8000.0, category="hotel", gst_number="29ABCDE1234F1Z5", nights=8
    )
    dec, rule_id, _, _ = aggregate_findings(evaluate_structured_rules(_claim(), h_long))
    assert dec == "reject"
    assert rule_id == "H-3"

    t_over = BillExtraction(
        vendor="IRCTC", bill_number="T-5001", bill_date=date(2026, 2, 2),
        amount=5001.0, category="train", gst_number="29ABCDE1234F1Z5"
    )
    dec_t, rule_t, _, _ = aggregate_findings(evaluate_structured_rules(_claim(prior_approval_id="APR-1"), t_over))
    assert dec_t == "reject"
    assert rule_t == "T-3"


def test_decimal_meal_cap_precision():
    ext = BillExtraction(
        vendor="Cafe", bill_number="M-400", bill_date=date(2026, 2, 2),
        amount=400.00, category="meal"
    )
    dec_ok, _, _, _ = aggregate_findings(evaluate_structured_rules(_claim(), ext, daily_meal_total_existing=400.00))
    assert dec_ok == "approve"

    ext_over = BillExtraction(
        vendor="Cafe", bill_number="M-400-1", bill_date=date(2026, 2, 2),
        amount=400.01, category="meal"
    )
    dec_rej, rule_id, _, _ = aggregate_findings(evaluate_structured_rules(_claim(), ext_over, daily_meal_total_existing=400.00))
    assert dec_rej == "reject"
    assert rule_id == "M-1"
