# Data Documentation

## Source & Generation Method
- **Synthetic Only**: 100% synthetic data generated with a deterministic seed (`SEED = 42` in `scripts/generate_data.py`). No real people, employees, vendors, or bills are used.
- **Claims Dataset (`data/raw/all_claims.json`)**: 100 synthetic expense claims across `meal`, `cab`, `hotel`, and `train` categories, including ~20 rendered PDFs (`data/raw/pdfs/`, created with `reportlab`, read with `pdfplumber`).
- **Claims History (`data/raw/claims_history.csv`)**: 50,000 synthetic historical claims across 250 employees and ~13 months for indexing, cross-claim daily meal aggregation, and duplicate detection benchmarks.

## Messy & Boundary Cases Included
- Messy currency formatting (`Rs. 1,250.00`, `INR1250`, `₹1.2k`)
- Mixed date formats (`YYYY-MM-DD`, `DD/MM/YYYY`, `DD-MM-YYYY`, `DD Mon YYYY`)
- Invalid / missing GSTINs on high-value bills
- Alcohol line items on meal bills
- Bills dated outside `travel_start_date..travel_end_date`
- Line-item sum mismatches
- Boundary values around policy thresholds: meals ₹799/₹800/₹801, cabs 20:59/21:01/airport, hotels ₹4,000/₹4,001/₹8,500, trains ₹3,500/₹3,501

## Train / Dev / Sealed Test Split
- `scripts/split_data.py` uses `SEED = 42` to shuffle the first 100 claims and seal **30 claims** into `data/processed/sealed_test.json` and **70 claims** into `data/processed/dev.json`, then appends 10 harder messy/prose/OCR/judgment cases exclusively to `dev.json` (**80 dev claims total**; `35` marked `hand_reviewed: true`).
- **Anti-leakage rule**: The sealed test split is created before any tuning or prompt iteration and evaluated only once at the end.

## Known Gaps & Label Circularity
- Synthetic claims generated from boundary templates share assumptions with the policy rules, which can inflate baseline accuracy unless supplemented by hand-reviewed and ambiguous cases.
- **Mitigation**: Hand-review at least 30 generated labels and include genuinely ambiguous/messy cases before final evaluation.
