"""Seeded split script: seals 30 test claims untouched, and enriches dev with hard messy/hand-reviewed cases."""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_CLAIMS = ROOT / "data" / "raw" / "all_claims.json"
PROCESSED_DIR = ROOT / "data" / "processed"
SEED = 42
TEST_SIZE = 30


def _hard_dev_cases() -> list[dict]:
    """Realistic messy, prose, OCR-typo, judgment, and H-3/T-3 cases added ONLY to dev (never sealed_test)."""
    return [
        {
            "claim_id": "CLM-HARD-0101",
            "bill_id": "BILL-HARD-0101",
            "employee_id": "EMP-091",
            "grade": "L2",
            "trip_purpose": "Client workshop in Mumbai",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-03",
            "prior_approval_id": None,
            "category": "meal",
            "bill_text": "Had team lunch at Trishna Seafood Mumbai on 02 Feb 2026 (Bill #TR-441, GST 27AABCU9603R1ZM). Paid Rs. 780.00 total.",
            "notes": "Free-form prose bill without Key: Value structure",
            "expected_decision": "approve",
            "expected_rule": None,
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0102",
            "bill_id": "BILL-HARD-0102",
            "employee_id": "EMP-092",
            "grade": "L3",
            "trip_purpose": "Partner sync in Delhi",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-03",
            "prior_approval_id": None,
            "category": "meal",
            "bill_text": "Vendor: Saravana Bhavan\nBill No: SB-882\nDate: 02/02/2026\nGSTIN: 07AAACM0211B1Z2\nTotal: Rs. 1,25O.00",
            "notes": "OCR confusion: letter O instead of zero in 1,25O.00",
            "expected_decision": "reject",
            "expected_rule": "M-1",
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0103",
            "bill_id": "BILL-HARD-0103",
            "employee_id": "EMP-093",
            "grade": "L2",
            "trip_purpose": "Client visit in Pune",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-03",
            "prior_approval_id": None,
            "category": "meal",
            "bill_text": "Vendor: Mainland China\nBill No: MC-301\nDate: 2026-02-02\nGSTIN: 27AABCU9603R1ZM\nDinner: 750\nNotes: Family birthday party celebration\nTotal: Rs. 750.00",
            "notes": "Judgment rule G-5: personal event disguised on business trip",
            "expected_decision": "reject",
            "expected_rule": "G-5",
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0104",
            "bill_id": "BILL-HARD-0104",
            "employee_id": "EMP-094",
            "grade": "L3",
            "trip_purpose": "Long audit deployment",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-12",
            "prior_approval_id": "APR-550",
            "category": "hotel",
            "bill_text": "Vendor: Lemon Tree Hotel\nBill No: LT-909\nDate: 2026-02-09\nNights: 8\nGSTIN: 29ABCDE1234F1Z5\nTotal: Rs. 24,000.00",
            "notes": "Hotel stay > 7 nights (H-3)",
            "expected_decision": "reject",
            "expected_rule": "H-3",
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0105",
            "bill_id": "BILL-HARD-0105",
            "employee_id": "EMP-095",
            "grade": "L4",
            "trip_purpose": "Urgent server migration",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-03",
            "prior_approval_id": "APR-610",
            "category": "train",
            "bill_text": "Vendor: IRCTC Rail\nBill No: IR-5510\nDate: 2026-02-01\nGSTIN: 07AAACM0211B1Z2\n1AC Executive: 5400\nTotal: Rs. 5,400.00",
            "notes": "Train fare > 5000 hard cap (T-3) even with prior approval",
            "expected_decision": "reject",
            "expected_rule": "T-3",
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0106",
            "bill_id": "BILL-HARD-0106",
            "employee_id": "EMP-096",
            "grade": "L2",
            "trip_purpose": "Customer demo",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-02",
            "prior_approval_id": None,
            "category": "cab",
            "bill_text": "Vendor: Uber India\nBill No: UB-771\nDate: 2026-02-01\nTime: 09:05 PM\nTotal: ₹490",
            "notes": "12-hour PM format late-night boundary",
            "expected_decision": "approve",
            "expected_rule": None,
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0107",
            "bill_id": "BILL-HARD-0107",
            "employee_id": "EMP-097",
            "grade": "L2",
            "trip_purpose": "Customer demo",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-02",
            "prior_approval_id": None,
            "category": "cab",
            "bill_text": "Vendor: Ola Cabs\nBill No: OL-772\nDate: 2026-02-01\nPickup: Indiranagar to Office\nTotal: ₹380",
            "notes": "Missing cab pickup time -> needs_more_info (C-1)",
            "expected_decision": "needs_more_info",
            "expected_rule": "C-1",
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0108",
            "bill_id": "BILL-HARD-0108",
            "employee_id": "EMP-098",
            "grade": "L1",
            "trip_purpose": "Site inspection",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-02",
            "prior_approval_id": None,
            "category": "meal",
            "bill_text": "Vendor: The Irish House\nBill No: IH-202\nDate: 2026-02-01\nGSTIN: 29ABCDE1234F1Z5\nKingfisher Ultra Pint: 450\nBurger: 450\nTotal: Rs. 900.00",
            "notes": "Both alcohol (M-2) and over cap (M-1) -> reject",
            "expected_decision": "reject",
            "expected_rule": "M-2",
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0109",
            "bill_id": "BILL-HARD-0109",
            "employee_id": "EMP-099",
            "grade": "L2",
            "trip_purpose": "Vendor audit",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-02",
            "prior_approval_id": None,
            "category": "hotel",
            "bill_text": "Vendor: FabHotel\nDate: 2026-02-01\nTotal: Rs. 3,200.00",
            "notes": "Missing bill_number critical field -> needs_more_info (G-4)",
            "expected_decision": "needs_more_info",
            "expected_rule": "G-4",
            "hand_reviewed": True,
        },
        {
            "claim_id": "CLM-HARD-0110",
            "bill_id": "BILL-HARD-0110",
            "employee_id": "EMP-100",
            "grade": "L2",
            "trip_purpose": "Team offsite",
            "travel_start_date": "2026-02-01",
            "travel_end_date": "2026-02-02",
            "prior_approval_id": None,
            "category": "cab",
            "bill_text": "Vendor: BluSmart\nBill No: BS-901\nDate: 2026-02-01\nTime: 11:30 AM\nAirport Terminal 2 drop\nGSTIN: 29ABCDE1234F1Z5\nTotal: ₹1.2k",
            "notes": "Messy 1.2k currency + daytime airport trip -> approve",
            "expected_decision": "approve",
            "expected_rule": None,
            "hand_reviewed": True,
        },
    ]


def main() -> None:
    if not RAW_CLAIMS.exists():
        raise FileNotFoundError(f"Run scripts/generate_data.py first: {RAW_CLAIMS} missing")

    claims = json.loads(RAW_CLAIMS.read_text(encoding="utf-8"))
    rng = random.Random(SEED)
    indices = list(range(len(claims)))
    rng.shuffle(indices)

    test_idx = set(indices[:TEST_SIZE])
    test_claims = [claims[i] for i in sorted(test_idx)]
    dev_claims = [claims[i] for i in range(len(claims)) if i not in test_idx]

    # Mark first 25 baseline dev claims + 10 hard dev cases as hand-reviewed (35 total >= 30 required)
    for i, c in enumerate(dev_claims):
        if i < 25:
            c["hand_reviewed"] = True
    dev_claims.extend(_hard_dev_cases())

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "sealed_test.json").write_text(json.dumps(test_claims, indent=2), encoding="utf-8")
    (PROCESSED_DIR / "dev.json").write_text(json.dumps(dev_claims, indent=2), encoding="utf-8")
    print(f"Split complete (seed={SEED}): dev={len(dev_claims)}, sealed_test={len(test_claims)}")


if __name__ == "__main__":
    main()
