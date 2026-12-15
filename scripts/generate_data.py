"""Generate seeded synthetic claims (~100 incl. boundary & messy cases + ~20 PDFs) and 50,000 history rows."""
from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.pdf_extractor import write_text_to_pdf

SEED = 42
RAW_DIR = ROOT / "data" / "raw"
PDF_DIR = RAW_DIR / "pdfs"

VALID_GSTS = [
    "29ABCDE1234F1Z5",
    "27AABCU9603R1ZM",
    "07AAACM0211B1Z2",
    "33AABCS1429B1Z8",
]


def _make_claim_record(
    idx: int,
    rng: random.Random,
    category: str,
    amount_str: str,
    expected_decision: str,
    expected_rule: str | None,
    vendor: str,
    bill_date: date,
    travel_start: date,
    travel_end: date,
    gst: str | None = None,
    bill_time: str | None = None,
    prior_approval_id: str | None = None,
    nights: int | None = None,
    extra_line: str = "",
    trip_purpose: str = "Client onboarding meeting in Bengaluru",
    notes: str = "",
) -> dict:
    bill_no = f"INV-{2026000 + idx}"
    date_formats = [
        bill_date.strftime("%Y-%m-%d"),
        bill_date.strftime("%d/%m/%Y"),
        bill_date.strftime("%d-%m-%Y"),
        bill_date.strftime("%d %b %Y"),
    ]
    date_str = date_formats[idx % len(date_formats)]

    lines = [
        f"Vendor: {vendor}",
        f"Bill No: {bill_no}",
        f"Date: {date_str}",
    ]
    if bill_time:
        lines.append(f"Time: {bill_time}")
    if nights:
        lines.append(f"Nights: {nights}")
    if gst:
        lines.append(f"GSTIN: {gst}")
    if extra_line:
        lines.append(extra_line)
    lines.append(f"Total: {amount_str}")

    return {
        "claim_id": f"CLM-{idx:04d}",
        "bill_id": f"BILL-{idx:04d}",
        "employee_id": f"EMP-{(idx % 20) + 1:03d}",
        "grade": rng.choice(["L1", "L2", "L3", "L4", "M1"]),
        "trip_purpose": trip_purpose,
        "travel_start_date": travel_start.isoformat(),
        "travel_end_date": travel_end.isoformat(),
        "prior_approval_id": prior_approval_id,
        "category": category,
        "bill_text": "\n".join(lines),
        "notes": notes,
        "expected_decision": expected_decision,
        "expected_rule": expected_rule,
        "hand_reviewed": False,
    }


def generate_claims(n_total: int = 100) -> list[dict]:
    rng = random.Random(SEED)
    base_date = date(2026, 2, 1)
    claims: list[dict] = []

    # 1. Boundary cases (meals ₹799/800/801, cabs 20:59/21:00/airport, hotels ₹4000/4001/8001, train ₹3500/3501)
    boundary_specs = [
        ("meal", "Rs. 799.00", "approve", None, "Udupi Sagar", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[0], None, None, None, "Thali Meal: Rs. 799.00"),
        ("meal", "INR800", "approve", None, "Darshini Express", base_date + timedelta(days=1), base_date, base_date + timedelta(days=3), VALID_GSTS[1], None, None, None, "Lunch Combo: 800"),
        ("meal", "₹801", "reject", "M-1", "Spice Garden", base_date + timedelta(days=2), base_date, base_date + timedelta(days=3), VALID_GSTS[2], None, None, None, "Dinner Buffet: 801"),
        ("cab", "₹450", "reject", "C-1", "Uber India", base_date, base_date, base_date + timedelta(days=2), None, "20:59", None, None, "Local city ride"),
        ("cab", "Rs. 480.00", "approve", None, "Ola Cabs", base_date, base_date, base_date + timedelta(days=2), None, "21:01", None, None, "Late night office return"),
        ("cab", "₹1.2k", "approve", None, "Meru Cabs", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[0], "14:15", None, None, "Pickup: Kempegowda Airport Terminal 1"),
        ("hotel", "Rs. 4,000.00", "approve", None, "Lemon Tree Hotel", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[1], None, None, 1, "Room Rent: 4000"),
        ("hotel", "Rs. 4,001.00", "needs_more_info", "H-1", "Taj Vivanta", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[2], None, None, 1, "Room Rent: 4001"),
        ("hotel", "₹8,500", "reject", "H-2", "Oberoi Luxury", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[3], None, "APR-999", 1, "Suite: 8500"),
        ("train", "INR3500", "approve", None, "IRCTC Rail", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[0], None, None, None, "Shatabdi Express 3AC"),
        ("train", "Rs. 3,501.00", "needs_more_info", "T-1", "IRCTC Rail", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[0], None, None, None, "Rajdhani 2AC"),
    ]

    idx = 1
    for spec in boundary_specs:
        claims.append(_make_claim_record(idx, rng, *spec))
        idx += 1

    # 2. Messy cases (alcohol, outside travel dates, bad GST, missing vendor, mismatch total)
    messy_specs = [
        ("meal", "Rs. 650.00", "reject", "M-2", "Brewsky Pub", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[0], None, None, None, "Craft Beer: 350\nPasta: 300"),
        ("meal", "₹420", "reject", "G-2", "Cafe Coffee Day", base_date + timedelta(days=5), base_date, base_date + timedelta(days=2), None, None, None, None, "Snacks outside travel dates"),
        ("hotel", "Rs. 2,500.00", "needs_more_info", "G-1", "Treebo Inn", base_date, base_date, base_date + timedelta(days=2), "29BADGST123", None, None, 1, "Room Tariff: 2500"),
        ("meal", "Rs. 700.00", "needs_more_info", "G-4", "MTR Restaurant", base_date, base_date, base_date + timedelta(days=2), VALID_GSTS[1], None, None, None, "Dosa: 200\nCoffee: 100"),
    ]
    for spec in messy_specs:
        claims.append(_make_claim_record(idx, rng, *spec))
        idx += 1

    # 3. Fill up to n_total synthetic claims
    while len(claims) < n_total:
        cat = rng.choice(["meal", "cab", "hotel", "train"])
        d = base_date + timedelta(days=rng.randint(0, 14))
        t_start = d
        t_end = d + timedelta(days=rng.randint(1, 3))
        gst = rng.choice(VALID_GSTS)

        if cat == "meal":
            amt = rng.choice([250, 420, 610, 780, 950, 1100])
            dec = "approve" if amt <= 800 else "reject"
            rule = None if dec == "approve" else "M-1"
            fmt_amt = rng.choice([f"Rs. {amt:,.2f}", f"INR{amt}", f"₹{amt}"])
            claims.append(_make_claim_record(idx, rng, cat, fmt_amt, dec, rule, rng.choice(["Haldirams", "Saravana Bhavan", "Biryani Blues"]), d, t_start, t_end, gst if amt > 500 else None, extra_line=f"Meal Box: {amt}"))
        elif cat == "cab":
            hr = rng.choice([10, 14, 21, 22, 23])
            airport = rng.random() < 0.35
            amt = rng.choice([320, 680, 1200, 1750])
            apr = "APR-101" if (amt > 1500 and rng.random() < 0.5) else None
            if hr < 21 and not airport:
                dec, rule = "reject", "C-1"
            elif amt > 1500 and not apr:
                dec, rule = "needs_more_info", "C-2"
            else:
                dec, rule = "approve", None
            claims.append(_make_claim_record(idx, rng, cat, f"₹{amt}", dec, rule, rng.choice(["Uber", "Ola", "BluSmart"]), d, t_start, t_end, gst if amt > 500 else None, f"{hr:02d}:15", apr, extra_line="Airport drop" if airport else "City transit"))
        elif cat == "hotel":
            per_night = rng.choice([2200, 3500, 4500, 5500, 8400])
            apr = "APR-202" if (per_night > 4000 and rng.random() < 0.5) else None
            if per_night > 8000:
                dec, rule = "reject", "H-2"
            elif per_night > 4000 and not apr:
                dec, rule = "needs_more_info", "H-1"
            else:
                dec, rule = "approve", None
            claims.append(_make_claim_record(idx, rng, cat, f"Rs. {per_night:,.2f}", dec, rule, rng.choice(["Ginger Hotel", "Ibis", "Marriott"]), d, t_start, t_end, gst, None, apr, 1, f"Room Stay: {per_night}"))
        else:
            amt = rng.choice([850, 1800, 2900, 4200])
            apr = "APR-303" if (amt > 3500 and rng.random() < 0.5) else None
            if amt > 3500 and not apr:
                dec, rule = "needs_more_info", "T-1"
            else:
                dec, rule = "approve", None
            claims.append(_make_claim_record(idx, rng, cat, f"INR{amt}", dec, rule, "IRCTC", d, t_start, t_end, gst if amt > 500 else None, None, apr, extra_line=f"Rail Ticket: {amt}"))
        idx += 1

    # Generate ~20 PDFs for the first 20 claims
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    for c in claims[:20]:
        pdf_path = PDF_DIR / f"{c['claim_id']}.pdf"
        write_text_to_pdf(c["bill_text"], pdf_path)
        c["pdf_path"] = str(pdf_path.relative_to(ROOT))

    return claims


def generate_claims_history(n_rows: int = 50_000, output_csv: Path = RAW_DIR / "claims_history.csv") -> Path:
    rng = random.Random(SEED + 1)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    start = date(2025, 1, 1)
    vendors = {
        "meal": ["Udupi Sagar", "Haldirams", "Biryani Blues", "Saravana Bhavan"],
        "cab": ["Uber India", "Ola Cabs", "BluSmart", "Meru Cabs"],
        "hotel": ["Lemon Tree", "Ginger Hotel", "Ibis", "Treebo Inn"],
        "train": ["IRCTC Rail", "Konkan Railway"],
    }
    categories = ["meal", "cab", "hotel", "train"]

    with output_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["employee_id", "bill_date", "vendor", "bill_number", "amount", "category"])
        for i in range(1, n_rows + 1):
            emp = f"EMP-{(i % 250) + 1:03d}"
            bdate = (start + timedelta(days=rng.randint(0, 390))).isoformat()
            cat = rng.choice(categories)
            vendor = rng.choice(vendors[cat])
            bill_no = f"HIST-{i:06d}"
            amt = round(rng.uniform(120, 4500), 2)
            writer.writerow([emp, bdate, vendor, bill_no, amt, cat])

    return output_csv


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    claims = generate_claims(100)
    claims_path = RAW_DIR / "all_claims.json"
    claims_path.write_text(json.dumps(claims, indent=2), encoding="utf-8")
    hist_path = generate_claims_history(50_000)
    print(f"Generated {len(claims)} claims -> {claims_path}")
    print(f"Generated 50,000 history rows -> {hist_path}")


if __name__ == "__main__":
    main()
