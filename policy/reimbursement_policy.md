# Company Travel & Expense Reimbursement Policy (Draft v1.0)

Effective Date: 2026-01-01  
Currency: INR (₹)

---

## 1. General & Documentation Rules

- **G-1 [structured] Valid GSTIN Format**: Every tax invoice from a GST-registered vendor must carry a valid 15-character Indian GSTIN matching `^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`. Missing or malformed GSTIN on bills above ₹500 triggers `needs_more_info`.
- **G-2 [structured] Bill Within Travel Dates**: All expense bills (meals, cabs, hotels, trains) must fall on or between the claim's `travel_start_date` and `travel_end_date`. Bills dated outside travel dates are rejected.
- **G-3 [structured] Duplicate Bill Prevention**: Submitting a bill with the same vendor, bill number, bill date, and amount as an existing or historical claim is strictly rejected.
- **G-4 [structured] Arithmetic & Total Consistency**: Extracted line items (plus taxes, if itemized) must reconcile with the billed total within ₹2.00 rounding tolerance. Unclear or mismatched totals trigger `needs_more_info`.
- **G-5 [judgment] Business Purpose Alignment**: Expenses must reasonably align with the stated `trip_purpose` on the claim form (e.g., client visit, conference, site audit). Personal or unrelated expenses are rejected.

---

## 2. Meals

- **M-1 [structured] Daily Meal Cap**: Total meal reimbursements per employee per calendar day are capped at **₹800** across all submitted meal bills for that day (`SUM(amount) OVER (PARTITION BY employee_id, bill_date)`). Claims pushing the daily total above ₹800 are rejected.
- **M-2 [structured] No Alcohol Reimbursement**: Alcoholic beverages (beer, wine, spirits, liquor, cocktails, bar charges) are never reimbursable. Any meal bill containing alcohol line items is rejected in full.

---

## 3. Local Cabs & Ground Transport

- **C-1 [structured] Late-Night or Airport Cab Eligibility**: Local cab rides are reimbursable **only** if the pickup time is at or after **21:00 (9:00 PM)** (up to 05:59 AM), **or** if the trip is to/from an airport (indicated in pickup/drop/notes or trip purpose). Daytime non-airport cab claims are rejected.
- **C-2 [structured] Single Cab Ride Cap**: Individual cab rides exceeding **₹1,500** require prior manager approval (`prior_approval_id`). Without prior approval, the claim triggers `needs_more_info`.

---

## 4. Hotels & Accommodation

- **H-1 [structured] Nightly Hotel Cap & Prior Approval**: Hotel accommodation up to **₹4,000 per night** is eligible for standard grades. Stays exceeding **₹4,000 per night** require a valid `prior_approval_id`; missing prior approval triggers `needs_more_info`.
- **H-2 [structured] Maximum Hotel Cap**: Hotel stays exceeding **₹8,000 per night** regardless of grade or approval are rejected unless executive exception applies (not covered under standard policy).
- **H-3 [structured] Maximum Hotel Nights**: A single hotel claim may cover at most **7 nights**; stays exceeding 7 nights are rejected.

---

## 5. Train Travel

- **T-1 [structured] Eligible Train Class & Fare Cap**: Train travel (IRCTC / Indian Railways) is reimbursable up to **₹3,500** per ticket for AC 3-Tier / AC Chair Car / Sleeper. Tickets above **₹3,500** (up to ₹5,000) require `prior_approval_id` (otherwise `needs_more_info`).
- **T-2 [judgment] Tatkal / Cancellation Charges**: Tatkal surcharge is reimbursable only when justified by urgent business travel in `trip_purpose`; voluntary cancellation fees are rejected.
- **T-3 [structured] Maximum Train Fare Cap**: Train tickets exceeding **₹5,000** per journey are rejected under standard policy.
