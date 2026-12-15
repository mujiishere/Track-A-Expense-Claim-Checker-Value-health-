from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Iterable

from src.models import BillExtraction


def money(value: Any) -> Decimal:
    """Convert numeric or string currency values into Decimal quantized to 0.01."""
    return Decimal(str(value)).quantize(Decimal("0.01"))

# Exact GSTIN regex from Track A Additions plan
GST_REGEX = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

ALCOHOL_KEYWORDS = {
    "beer",
    "wine",
    "whisky",
    "whiskey",
    "vodka",
    "rum",
    "gin",
    "cocktail",
    "liquor",
    "kingfisher",
    "heineken",
    "bar",
    "spirits",
}


def validate_gst(gst_number: str | None) -> bool:
    if not gst_number:
        return False
    return bool(GST_REGEX.match(gst_number.strip().upper()))


def parse_currency(raw_value: str | int | float | None) -> float | None:
    """Parse messy INR formats like 'Rs. 1,250.00', 'INR1250', '₹1.2k'."""
    if raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return round(float(raw_value), 2)

    text = str(raw_value).strip()
    if not text:
        return None

    text = text.replace(",", "").replace("₹", "").strip()
    text = re.sub(r"^(?:rs\.?|inr)\s*", "", text, flags=re.IGNORECASE).strip()

    k_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*k", text, flags=re.IGNORECASE)
    if k_match:
        return round(float(k_match.group(1)) * 1000.0, 2)

    num_match = re.search(r"(\d+(?:\.\d+)?)", text)
    if num_match:
        return round(float(num_match.group(1)), 2)
    return None


def parse_date_flexible(raw_date: str | date | None) -> date | None:
    """Parse mixed date formats such as YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY, DD Mon YYYY."""
    if raw_date is None:
        return None
    if isinstance(raw_date, date) and not isinstance(raw_date, datetime):
        return raw_date

    text = str(raw_date).strip()
    if not text:
        return None

    formats = (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%Y/%m/%d",
        "%d-%b-%Y",
    )
    for fmt in formats:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_time_flexible(raw_time: str | time | None) -> time | None:
    if raw_time is None:
        return None
    if isinstance(raw_time, time):
        return raw_time

    text = str(raw_time).strip().upper()
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def contains_alcohol(items: Iterable[str], notes: str | None = None, raw_text: str | None = None) -> bool:
    haystack = " ".join(list(items) + [notes or "", raw_text or ""]).lower()
    return any(re.search(rf"\b{re.escape(kw)}\b", haystack) for kw in ALCOHOL_KEYWORDS)


def validate_extraction(extraction: BillExtraction) -> tuple[list[str], list[str]]:
    """
    Validate extracted fields.
    Returns (missing_critical_fields, validation_warnings).
    """
    missing_critical: list[str] = []
    warnings: list[str] = []

    if not extraction.vendor or not extraction.vendor.strip():
        missing_critical.append("vendor")
    if extraction.bill_date is None:
        missing_critical.append("bill_date")
    if extraction.amount is None or money(extraction.amount) <= Decimal("0.00"):
        missing_critical.append("amount")
    if extraction.category is None:
        missing_critical.append("category")
    if not extraction.bill_number or not extraction.bill_number.strip():
        missing_critical.append("bill_number")

    if extraction.amount is not None and extraction.items:
        item_sum = sum((money(item.amount) for item in extraction.items), Decimal("0.00"))
        if abs(item_sum - money(extraction.amount)) > Decimal("2.00"):
            warnings.append(
                f"items_sum_mismatch: items total {item_sum:.2f} != bill amount {money(extraction.amount):.2f}"
            )

    if extraction.amount is not None and money(extraction.amount) > Decimal("500.00"):
        if not validate_gst(extraction.gst_number):
            warnings.append("invalid_or_missing_gst")

    return missing_critical, warnings
