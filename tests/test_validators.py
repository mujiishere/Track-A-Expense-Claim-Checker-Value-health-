from datetime import date, time

from src.models import BillExtraction, LineItem
from src.validators import (
    contains_alcohol,
    parse_currency,
    parse_date_flexible,
    parse_time_flexible,
    validate_extraction,
    validate_gst,
)


def test_gst_regex():
    assert validate_gst("29ABCDE1234F1Z5") is True
    assert validate_gst("27AABCU9603R1ZM") is True
    assert validate_gst("29BADGST123") is False
    assert validate_gst(None) is False


def test_parse_currency_messy_formats():
    assert parse_currency("Rs. 1,250.00") == 1250.0
    assert parse_currency("INR1250") == 1250.0
    assert parse_currency("₹1.2k") == 1200.0
    assert parse_currency("₹ 801") == 801.0


def test_parse_date_and_time_formats():
    assert parse_date_flexible("2026-02-05") == date(2026, 2, 5)
    assert parse_date_flexible("05/02/2026") == date(2026, 2, 5)
    assert parse_date_flexible("05-02-2026") == date(2026, 2, 5)
    assert parse_date_flexible("05 Feb 2026") == date(2026, 2, 5)
    assert parse_time_flexible("21:05") == time(21, 5)
    assert parse_time_flexible("9:05 PM") == time(21, 5)


def test_alcohol_detection():
    assert contains_alcohol(["Craft Beer", "Pasta"]) is True
    assert contains_alcohol(["Masala Dosa", "Filter Coffee"]) is False


def test_validate_extraction_sum_mismatch():
    ext = BillExtraction(
        vendor="MTR",
        bill_number="B-1",
        bill_date=date(2026, 2, 2),
        amount=700.0,
        category="meal",
        gst_number="29ABCDE1234F1Z5",
        items=[LineItem(description="Dosa", amount=200.0)],
    )
    missing, warnings = validate_extraction(ext)
    assert missing == []
    assert any(w.startswith("items_sum_mismatch") for w in warnings)


def test_validate_extraction_rejects_zero_amount():
    ext = BillExtraction(
        vendor="MTR",
        bill_number="B-0",
        bill_date=date(2026, 2, 2),
        amount=0.0,
        category="meal",
    )
    missing, _ = validate_extraction(ext)
    assert "amount" in missing
