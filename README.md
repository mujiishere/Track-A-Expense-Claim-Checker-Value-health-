# Track A: Expense Claim Checker (Hybrid LLM / RAG + SQL Rule Engine)

An automated finance-claim reviewer that extracts fields from expense bills (text or PDF), retrieves relevant policy rules via PostgreSQL full-text search, enforces structured & cross-claim rules in SQL and deterministic `Decimal` code, and explains every decision with cited policy rule IDs.

## Approach

1. **Extract**: LLM (`Cache -> Gemini -> Groq -> Ollama -> regex fallback`, using `tenacity` retries and JSON caching for key-free reproducibility) parses raw bill text/PDF (`pdfplumber`) into a strict Pydantic `BillExtraction` schema.
2. **Validate**: Deterministic validators check GSTIN format (`^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$`), messy INR formats (`Rs. 1,250.00`, `INR1250`, `₹1.2k`), flexible date/time formats, `amount > 0`, alcohol items, and `Decimal` item-to-total arithmetic.
3. **Retrieve (RAG)**: Category-filtered PostgreSQL full-text search (`policy_rules.tsv` with GIN index) ranks and fetches the top 4–5 policy rules.
4. **Decide**: Structured rules (daily ₹800 meal cap via SQL `SUM() OVER (PARTITION BY employee_id, bill_date)`, duplicate composite unique index, cab time/airport checks, hotel/train caps & max 7 nights, travel dates) are evaluated deterministically; judgment rules are evaluated by the LLM given only that rule's text.
5. **Aggregate (Decision Precedence)**:
   1. Missing critical field → `needs_more_info`
   2. Duplicate bill → `reject` (`G-3`)
   3. Hard violation → `reject` (with primary `rule_id`)
   4. Approval or evidence missing → `needs_more_info`
   5. Otherwise → `approve`
6. **Explain & Save**: One-line explanation citing only retrieved rules and evidence numbers, written with an audit record in one ACID PostgreSQL transaction.

## Dev Results (`n = 80`, cached/reproducible without API keys)
- **B0** (Majority Class): `0.4875`
- **B1** (LLM-only, full policy, `n = 30`): `0.8333`
- **B2** (RAG + LLM, no rule engine, `n = 30`): `0.8000`
- **Ours** (Hybrid): **`0.9875`** (Rule citation accuracy: **`0.9756`**, RAG `recall@5`: **`0.9512`**)

See [docs/evaluation.md](docs/evaluation.md) and [docs/data_model.md](docs/data_model.md) for confusion matrices, 8 observed error/disagreement analyses, and `EXPLAIN (ANALYZE, BUFFERS)` query plans.

## Quickstart (Fresh Clone)

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
docker compose up -d
.\.venv\Scripts\python.exe scripts/generate_data.py
.\.venv\Scripts\python.exe scripts/split_data.py
.\.venv\Scripts\python.exe scripts/load_db.py
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe scripts/evaluate.py --split dev
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload
```

## Team Ownership
- **Person A (`mujiishere`)**: Deterministic data & rule layer (`Decimal` money math, `H-3`/`T-3` rules, `majority_label` baseline, `pyproject.toml`, `DATA.md`, `db/schema.sql`, query plans).
- **Person B (`Naish06`)**: LLM extraction/caching/fallback chain, validators & PDF handling, PostgreSQL FTS RAG, FastAPI app (`/decide`, `/claims/{id}`, `/health`, `/version`), evaluation harness & docs.

## API Endpoints & Documentation
- `POST /decide` · `GET /claims/{claim_id}` · `GET /health` · `GET /version` · OpenAPI at `GET /docs`
- Docs: [DATA.md](DATA.md) · [Architecture](docs/architecture.md) · [Data Model & Plans](docs/data_model.md) · [API Reference](docs/api_reference.md) · [Evaluation](docs/evaluation.md) · [Runbook](docs/runbook.md) · [Limitations](docs/limitations.md) · [AI Usage](AI_USAGE.md)
